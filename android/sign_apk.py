"""Signs the app that GitHub built, so that Android installs it, and adds the
printed card sets before.

Usage: python3 android/sign_apk.py schafkopf-unsigned.apk Schafkopf.apk

Needs `pip install cryptography`, but no Android tools. An update has to be
signed with the key of the installed app; with `--new-key` a missing key is
made, which is only right for the very first app.

The pictures of the card sets are the work of others. Everybody can download
what GitHub builds for a public repository, so they are only added here. An app
that is published needs `--without-card-sets`.

This is the APK Signature Scheme v2, which every Android since 7.0 checks:
https://source.android.com/docs/security/features/apksigning/v2
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import io
import os
import struct
import tarfile
import zipfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

KEY_FILE = Path(__file__).parent / "schafkopf-key.pem"
_CARD_SETS = "system/gui/assets/card_sets"
CARD_SETS = Path(__file__).parent.parent / _CARD_SETS
# python-for-android packs the whole game into this file.
_GAME = "assets/private.tar"

_RSA_WITH_SHA256 = 0x0103
_SCHEME_V2_ID = 0x7109871A
_MAGIC = b"APK Sig Block 42"
_CHUNK = 1024 * 1024
_END_OF_CENTRAL_DIRECTORY = b"PK\x05\x06"
_END_SIZE = 22


def _game_with(game: bytes, pictures: list[Path]) -> bytes:
    file = io.BytesIO(gzip.decompress(game))
    with tarfile.open(fileobj=file, mode="a", format=tarfile.USTAR_FORMAT) as archive:
        if any(name.startswith(_CARD_SETS) for name in archive.getnames()):
            raise ValueError("The app has card sets already")
        directory = tarfile.TarInfo(_CARD_SETS)
        directory.type = tarfile.DIRTYPE
        archive.addfile(directory)
        for picture in pictures:
            content = picture.read_bytes()
            entry = tarfile.TarInfo(f"{_CARD_SETS}/{picture.name}")
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return gzip.compress(file.getvalue(), mtime=0)


def with_card_sets(apk: bytes, pictures: list[Path]) -> bytes:
    """The unsigned app with these pictures of card sets."""

    result = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(apk)) as old,
        zipfile.ZipFile(result, "w") as new,
    ):
        for entry in old.infolist():
            content = old.read(entry)
            if entry.filename == _GAME:
                content = _game_with(content, pictures)
            copy = zipfile.ZipInfo(entry.filename, entry.date_time)
            copy.compress_type = entry.compress_type
            copy.external_attr = entry.external_attr
            if entry.compress_type == zipfile.ZIP_STORED:
                # Android reads these files directly, libraries as whole pages.
                step = 16384 if entry.filename.endswith(".so") else 4
                start = result.tell() + 30 + len(entry.filename.encode())
                # An extra field of zeros, which has at least 4 bytes.
                gap = -start % step
                if 0 < gap < 4:
                    gap += step
                copy.extra = bytes(2) + struct.pack("<H", gap - 4) + bytes(gap - 4) if gap else b""
            new.writestr(copy, content)
    return result.getvalue()


def _prefixed(*parts: bytes) -> bytes:
    """The parts one after the other, with their length before them."""

    content = b"".join(parts)
    return struct.pack("<I", len(content)) + content


def _content_digest(sections: tuple[bytes, ...]) -> bytes:
    digests = [
        hashlib.sha256(b"\xa5" + _prefixed(section[start : start + _CHUNK])).digest()
        for section in sections
        for start in range(0, len(section), _CHUNK)
    ]
    count = struct.pack("<I", len(digests))
    return hashlib.sha256(b"\x5a" + count + b"".join(digests)).digest()


def sign(apk: bytes, key: rsa.RSAPrivateKey, certificate: x509.Certificate) -> bytes:
    end = len(apk) - _END_SIZE
    if apk[end : end + 4] != _END_OF_CENTRAL_DIRECTORY:
        raise ValueError("Not a zip file, or one with a comment")
    (directory_size, directory) = struct.unpack_from("<II", apk, end + 12)
    if directory + directory_size != end or apk[directory - 16 : directory] == _MAGIC:
        raise ValueError("The app is damaged or signed already")

    # The position of the directory counts as if the signature wasn't there.
    digest = _content_digest((apk[:directory], apk[directory:end], apk[end:]))
    signed_data = b"".join(
        (
            _prefixed(_prefixed(struct.pack("<I", _RSA_WITH_SHA256), _prefixed(digest))),
            _prefixed(_prefixed(certificate.public_bytes(serialization.Encoding.DER))),
            _prefixed(),  # no further attributes
        )
    )
    signature = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    public_key = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    signer = _prefixed(
        _prefixed(signed_data),
        _prefixed(_prefixed(struct.pack("<I", _RSA_WITH_SHA256), _prefixed(signature))),
        _prefixed(public_key),
    )
    scheme = struct.pack("<I", _SCHEME_V2_ID) + _prefixed(signer)
    entry = struct.pack("<Q", len(scheme)) + scheme
    size = struct.pack("<Q", len(entry) + 8 + len(_MAGIC))
    block = size + entry + size + _MAGIC

    new_end = apk[end : end + 16] + struct.pack("<I", directory + len(block)) + apk[end + 20 :]
    return apk[:directory] + block + apk[directory:end] + new_end


def make_key(path: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Schafkopf")])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=36500))
        .sign(key, hashes.SHA256())
    )
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    # Never replaces a key, and only its owner may read it.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(pem + certificate.public_bytes(serialization.Encoding.PEM))


def main() -> None:
    parser = argparse.ArgumentParser(description="Sign the Android app")
    parser.add_argument("unsigned", type=Path)
    parser.add_argument("signed", type=Path)
    parser.add_argument("--key", type=Path, default=KEY_FILE)
    parser.add_argument("--new-key", action="store_true")
    parser.add_argument("--without-card-sets", action="store_true")
    args = parser.parse_args()

    if not args.key.exists():
        if not args.new_key:
            parser.error(f"{args.key} is missing; without it Android refuses the update")
        make_key(args.key)
    pem = args.key.read_bytes()
    key = serialization.load_pem_private_key(pem, password=None)
    certificate = x509.load_pem_x509_certificate(pem)
    assert isinstance(key, rsa.RSAPrivateKey)
    apk = args.unsigned.read_bytes()
    pictures = [] if args.without_card_sets else sorted(CARD_SETS.glob("*.png"))
    if pictures:
        apk = with_card_sets(apk, pictures)
    print("Card sets:", ", ".join(picture.stem for picture in pictures) or "none")
    args.signed.write_bytes(sign(apk, key, certificate))
    print(f"{args.signed} is ready to be installed")


if __name__ == "__main__":
    main()

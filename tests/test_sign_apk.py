import io
import os
import tarfile
import zipfile

import pytest

pytest.importorskip("cryptography")

from android import sign_apk
from cryptography import x509
from cryptography.hazmat.primitives import serialization

# Whether Android accepts the signature is checked by the workflow on GitHub,
# with the tools of Android.


@pytest.fixture
def key_file(tmp_path):
    path = tmp_path / "key.pem"
    sign_apk.make_key(path)
    return path


@pytest.fixture
def apk() -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("big", os.urandom(1_500_000))
    return file.getvalue()


def _sign(apk, key_file):
    pem = key_file.read_bytes()
    key = serialization.load_pem_private_key(pem, password=None)
    return sign_apk.sign(apk, key, x509.load_pem_x509_certificate(pem))


def test_a_signed_app_is_still_a_whole_archive(apk, key_file):
    signed = _sign(apk, key_file)

    with zipfile.ZipFile(io.BytesIO(signed)) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == ["big"]
    # Aligned files have to stay where they are.
    assert signed.startswith(apk[:1_500_000])


def _start_of(archive: zipfile.ZipFile, name: str) -> int:
    """Where the content of a file begins."""

    header = archive.getinfo(name).header_offset
    archive.fp.seek(header + 26)
    lengths = archive.fp.read(4)
    return header + 30 + int.from_bytes(lengths[:2], "little") + int.from_bytes(
        lengths[2:], "little"
    )


@pytest.mark.parametrize("length", range(1, 6))
def test_the_card_sets_are_added_to_the_game(tmp_path, key_file, length):
    game = io.BytesIO()
    with tarfile.open(fileobj=game, mode="w:gz", format=tarfile.USTAR_FORMAT) as archive:
        archive.addfile(tarfile.TarInfo("main.py"))
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("compressed", b"a" * 1000, zipfile.ZIP_DEFLATED)
        archive.writestr("a" * length, b"a" * length)
        archive.writestr("assets/private.tar", game.getvalue(), zipfile.ZIP_DEFLATED)
        archive.writestr("resources.arsc", b"resources")
        archive.writestr("lib/library.so", b"library")
    picture = tmp_path / "tavern.png"
    picture.write_bytes(b"cards")

    apk = sign_apk.with_card_sets(file.getvalue(), [picture])

    with zipfile.ZipFile(io.BytesIO(_sign(apk, key_file))) as archive:
        assert archive.testzip() is None
        assert archive.read("compressed") == b"a" * 1000
        assert archive.read("resources.arsc") == b"resources"
        assert archive.getinfo("compressed").compress_type == zipfile.ZIP_DEFLATED
        # Android refuses an app whose resources don't lie at such a position.
        assert _start_of(archive, "resources.arsc") % 4 == 0
        assert _start_of(archive, "lib/library.so") % 16384 == 0
        packed = archive.read("assets/private.tar")
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        assert "main.py" in archive.getnames()
        assert archive.extractfile("system/gui/assets/card_sets/tavern.png").read() == b"cards"
    with pytest.raises(ValueError):
        sign_apk.with_card_sets(apk, [picture])


@pytest.mark.parametrize("options, has_cards", (([], True), (["--without-card-sets"], False)))
def test_a_published_app_has_no_card_sets(tmp_path, key_file, monkeypatch, options, has_cards):
    game = io.BytesIO()
    with tarfile.open(fileobj=game, mode="w:gz", format=tarfile.USTAR_FORMAT) as archive:
        archive.addfile(tarfile.TarInfo("main.py"))
    unsigned, signed = tmp_path / "unsigned.apk", tmp_path / "signed.apk"
    with zipfile.ZipFile(unsigned, "w") as archive:
        archive.writestr("assets/private.tar", game.getvalue())
    (tmp_path / "tavern.png").write_bytes(b"cards")
    monkeypatch.setattr(sign_apk, "CARD_SETS", tmp_path)
    arguments = ["sign_apk.py", str(unsigned), str(signed), "--key", str(key_file), *options]
    monkeypatch.setattr("sys.argv", arguments)

    sign_apk.main()

    with zipfile.ZipFile(signed) as archive:
        packed = archive.read("assets/private.tar")
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        assert any("card_sets" in name for name in archive.getnames()) == has_cards


def test_an_app_is_not_signed_twice(apk, key_file):
    with pytest.raises(ValueError):
        _sign(_sign(apk, key_file), key_file)


def test_a_key_is_never_replaced_and_only_readable_for_its_owner(key_file):
    assert key_file.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        sign_apk.make_key(key_file)

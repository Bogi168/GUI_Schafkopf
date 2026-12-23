import io
import os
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


def test_an_app_is_not_signed_twice(apk, key_file):
    with pytest.raises(ValueError):
        _sign(_sign(apk, key_file), key_file)


def test_a_key_is_never_replaced_and_only_readable_for_its_owner(key_file):
    assert key_file.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        sign_apk.make_key(key_file)

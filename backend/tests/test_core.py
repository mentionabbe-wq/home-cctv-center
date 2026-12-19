from __future__ import annotations

import base64
import os

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.crypto import CredentialCipher, CredentialError


def _key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


def test_cipher_roundtrip_and_no_plaintext() -> None:
    cipher = CredentialCipher(_key())
    token = cipher.encrypt("rahasia-kamera")
    assert token is not None and "rahasia" not in token
    assert cipher.decrypt(token) == "rahasia-kamera"
    assert cipher.encrypt("") is None and cipher.decrypt(None) is None


def test_cipher_wrong_key_fails_cleanly() -> None:
    token = CredentialCipher(_key()).encrypt("x")
    with pytest.raises(CredentialError):
        CredentialCipher(_key()).decrypt(token)


@pytest.mark.parametrize(
    "secret,cred",
    [
        ("pendek", None),  # SECRET_KEY terlalu pendek
        ("s" * 48, "bukan-base64!!"),
        ("s" * 48, base64.urlsafe_b64encode(b"16-byte-saja....").decode()),
    ],
)
def test_settings_reject_weak_secrets(secret: str, cred: str | None) -> None:
    with pytest.raises(ValidationError):
        Settings(secret_key=secret, credential_key=cred or _key())

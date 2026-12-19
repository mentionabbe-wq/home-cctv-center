"""Enkripsi kredensial kamera (Fernet: AES-128-CBC + HMAC-SHA256).

Password/username kamera hanya disimpan dalam bentuk terenkripsi di database
dan hanya didekripsi di backend saat membangkitkan config Frigate atau
menguji koneksi. Nilai terdekripsi tidak pernah dikirim ke frontend.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class CredentialError(Exception):
    pass


class CredentialCipher:
    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, plaintext: str | None) -> str | None:
        if plaintext is None or plaintext == "":
            return None
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str | None) -> str | None:
        if token is None or token == "":
            return None
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise CredentialError(
                "Kredensial tidak bisa didekripsi — CREDENTIAL_KEY berubah atau data rusak"
            ) from exc

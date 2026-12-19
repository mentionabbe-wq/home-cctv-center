"""Hash password (Argon2id), token sesi, dan kebijakan password."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Parameter default argon2-cffi (RFC 9106 "low memory": t=3, m=64 MiB, p=4).
_hasher = PasswordHasher()

# Hash tiruan untuk menyamakan waktu respons saat username tidak ada
# (mencegah enumerasi username lewat perbedaan waktu).
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def password_problems(password: str, username: str | None = None) -> list[str]:
    """Kembalikan daftar alasan password ditolak (kosong = diterima)."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"minimal {MIN_PASSWORD_LENGTH} karakter")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"maksimal {MAX_PASSWORD_LENGTH} karakter")
    if username and username.lower() in password.lower():
        problems.append("tidak boleh memuat username")
    if len(set(password)) < 5:
        problems.append("terlalu sedikit variasi karakter")
    return problems


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Yang disimpan di DB hanya SHA-256 token; token asli hanya di cookie."""
    return hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()

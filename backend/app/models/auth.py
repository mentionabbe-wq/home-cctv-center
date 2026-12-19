"""Skema autentikasi & pengguna."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin", "operator", "viewer"]
USERNAME_PATTERN = r"^[A-Za-z0-9._-]{3,64}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class LoginRequest(_Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(_Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    role: Role
    is_active: bool
    must_change_password: bool
    last_login_at: str | None = None
    created_at: str | None = None


class MeOut(BaseModel):
    id: int
    username: str
    role: Role
    must_change_password: bool


class UserCreate(_Strict):
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=128)
    role: Role = "viewer"


class UserUpdate(_Strict):
    role: Role | None = None
    is_active: bool | None = None


class PasswordReset(_Strict):
    new_password: str = Field(min_length=1, max_length=128)


class AuditEntry(BaseModel):
    id: int
    ts: str
    user_id: int | None
    username: str | None
    action: str
    target: str | None
    detail: dict | list | None
    ip_address: str | None
    success: bool


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int

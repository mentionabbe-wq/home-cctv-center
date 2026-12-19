"""Skema respons API sistem/kesehatan."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class Liveness(BaseModel):
    status: Literal["ok"]
    version: str


class ComponentStatus(BaseModel):
    ok: bool
    detail: str | None = None


class Readiness(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: ComponentStatus
    frigate: ComponentStatus
    recordings_storage: ComponentStatus

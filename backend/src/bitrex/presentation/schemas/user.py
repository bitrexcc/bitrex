"""User and authentication wire schemas (``docs/API.md`` §7.1, §9)."""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from bitrex.domain.identity import RoleCode, UserStatus
from bitrex.presentation.schemas.common import CamelModel, CamelRequest, Timestamp


class UserSchema(CamelModel):
    id: UUID
    email: str
    display_name: str
    status: UserStatus
    roles: list[RoleCode]
    created_at: Timestamp
    last_active_at: Timestamp | None


class UserEnvelopeSchema(CamelModel):
    user: UserSchema


class AuthSessionSchema(CamelModel):
    access_token: str
    expires_in: int
    token_type: str
    user: UserSchema


class LogoutResultSchema(CamelModel):
    logged_out: bool


class RegisterRequestSchema(CamelRequest):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)


class LoginRequestSchema(CamelRequest):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

"""FastAPI dependencies: unit of work, authenticated principal, admin guard, idempotency.

Authentication is evaluated before authorization, which is evaluated before account status, which is
evaluated before entitlements (``docs/ARCHITECTURE.md`` §7). Each gate is a separate dependency so they
cannot be accidentally merged.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from bitrex.domain.errors import (
    AccountBlocked,
    AdminRequired,
    InvalidToken,
    Unauthenticated,
)
from bitrex.domain.identity import User
from bitrex.presentation.composition import (
    Container,
    Services,
    UnitOfWork,
    build_services,
)

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: User
    session_id: UUID
    roles: tuple[str, ...]


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


def get_uow(container: Annotated[Container, Depends(get_container)]) -> Iterator[UnitOfWork]:
    with container.new_uow() as uow:
        yield uow


def get_services(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    container: Annotated[Container, Depends(get_container)],
) -> Services:
    return build_services(uow, container)


def get_request_id(request: Request) -> str:
    return str(request.state.request_id)


def get_correlation_id(request: Request) -> UUID | None:
    raw = str(request.state.request_id)
    try:
        return UUID(raw)
    except ValueError:
        return None


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_auth(
    request: Request,
    container: Annotated[Container, Depends(get_container)],
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise Unauthenticated()

    claims = container.tokens.decode_access_token(
        credentials.credentials, now_epoch=int(container.clock.now().timestamp())
    )

    session = uow.sessions.get_session(claims.session_id)
    now = container.clock.now()
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise InvalidToken("The session is no longer active.")

    user = uow.users.get(claims.user_id)
    if user is None:
        raise InvalidToken()

    request.state.user_id = str(user.id)
    return AuthContext(
        user=user, session_id=claims.session_id, roles=tuple(role.value for role in user.roles)
    )


def require_active_user(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
) -> AuthContext:
    """Security gate for money-moving actions (blocked accounts keep read access)."""

    if not auth.user.is_active:
        raise AccountBlocked()
    return auth


def require_admin(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
) -> AuthContext:
    if not auth.user.is_admin:
        raise AdminRequired()
    return auth


def require_active_admin(
    auth: Annotated[AuthContext, Depends(require_admin)],
) -> AuthContext:
    if not auth.user.is_active:
        raise AccountBlocked()
    return auth


def get_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str | None:
    return idempotency_key


Uow = Annotated[UnitOfWork, Depends(get_uow)]
ServiceBundle = Annotated[Services, Depends(get_services)]
ContainerDep = Annotated[Container, Depends(get_container)]
CurrentAuth = Annotated[AuthContext, Depends(get_current_auth)]
ActiveAuth = Annotated[AuthContext, Depends(require_active_user)]
AdminAuth = Annotated[AuthContext, Depends(require_admin)]

"""Authentication endpoints (``docs/API.md`` §9)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from bitrex.domain.errors import AccountBlocked, InvalidToken
from bitrex.presentation.composition import Container
from bitrex.presentation.dependencies import (
    CurrentAuth,
    ServiceBundle,
    Uow,
    get_client_ip,
    get_container,
)
from bitrex.presentation.mappers import user_schema
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.user import (
    AuthSessionSchema,
    LoginRequestSchema,
    LogoutResultSchema,
    RegisterRequestSchema,
    UserEnvelopeSchema,
)

router = APIRouter(route_class=StrictQueryRoute, prefix="/auth", tags=["auth"])

ContainerDep = Annotated[Container, Depends(get_container)]


def _set_refresh_cookie(response: Response, container: Container, token: str) -> None:
    settings = container.settings
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_ttl_days * 86400,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="lax",
        path=settings.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response, container: Container) -> None:
    response.delete_cookie(
        key=container.settings.refresh_cookie_name,
        path=container.settings.refresh_cookie_path,
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserEnvelopeSchema,
)
def register(
    body: RegisterRequestSchema,
    request: Request,
    uow: Uow,
    services: ServiceBundle,
) -> UserEnvelopeSchema:
    user = services.auth.register(
        email=body.email,
        password=body.password,
        display_name=body.display_name,
        client_ip=get_client_ip(request),
    )
    uow.commit()
    return UserEnvelopeSchema(user=user_schema(user))


@router.post("/login", response_model=AuthSessionSchema)
def login(
    body: LoginRequestSchema,
    request: Request,
    response: Response,
    uow: Uow,
    services: ServiceBundle,
    container: ContainerDep,
) -> AuthSessionSchema:
    session = services.auth.login(
        email=body.email,
        password=body.password,
        client_ip=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    uow.commit()

    if session.refresh_token is not None:
        _set_refresh_cookie(response, container, session.refresh_token)

    return AuthSessionSchema(
        access_token=session.access_token,
        expires_in=session.expires_in,
        token_type="Bearer",
        user=user_schema(session.user),
    )


@router.post("/logout", response_model=LogoutResultSchema)
def logout(
    auth: CurrentAuth,
    response: Response,
    uow: Uow,
    services: ServiceBundle,
    container: ContainerDep,
) -> LogoutResultSchema:
    services.auth.logout(session_id=auth.session_id)
    uow.commit()
    _clear_refresh_cookie(response, container)
    return LogoutResultSchema(logged_out=True)


@router.post("/refresh", response_model=AuthSessionSchema)
def refresh(
    request: Request,
    response: Response,
    uow: Uow,
    services: ServiceBundle,
    container: ContainerDep,
) -> AuthSessionSchema:
    raw_token = request.cookies.get(container.settings.refresh_cookie_name)
    if not raw_token:
        raise InvalidToken("The refresh token is missing.")

    # The refresh token is a bearer credential in a cookie: an origin check prevents cross-site use.
    _require_same_origin(request, container)

    try:
        session = services.auth.refresh(refresh_token=raw_token, client_ip=get_client_ip(request))
    except (InvalidToken, AccountBlocked):
        # Fail-closed writes (reuse detection revokes the token family, a blocked account loses its
        # session) must survive the rejected request, so commit before the error propagates.
        uow.commit()
        raise
    uow.commit()

    if session.refresh_token is not None:
        _set_refresh_cookie(response, container, session.refresh_token)

    return AuthSessionSchema(
        access_token=session.access_token,
        expires_in=session.expires_in,
        token_type="Bearer",
        user=user_schema(session.user),
    )


@router.get("/me", response_model=UserEnvelopeSchema)
def me(auth: CurrentAuth, uow: Uow, services: ServiceBundle) -> UserEnvelopeSchema:
    services.auth.touch_activity(auth.user)
    uow.commit()
    return UserEnvelopeSchema(user=user_schema(auth.user))


def _require_same_origin(request: Request, container: Container) -> None:
    origin = request.headers.get("Origin")
    if origin is None:
        return
    allowed = container.settings.cors_origin_list
    if origin not in allowed:
        raise InvalidToken("The request origin is not allowed.")

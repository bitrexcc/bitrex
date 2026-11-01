"""Authentication use cases: registration, login, refresh rotation, logout, current user.

Evaluation order is fixed: authenticate, then account status, then (for trading) entitlement and risk.
Login returns one generic error for an unknown email and a wrong password, and verifies against a
dummy hash when the account does not exist so response timing does not disclose existence.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from bitrex.application import limits, validation
from bitrex.application.config import AppConfig
from bitrex.application.dto import AuthenticatedSession
from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.repositories import (
    IUnitOfWork,
    NewRefreshToken,
    NewSession,
)
from bitrex.application.ports.security import (
    IIpHasher,
    IPasswordHasher,
    IRateLimiter,
    ITokenService,
)
from bitrex.application.services.event_recorder import EventRecorder
from bitrex.application.services.ledger_service import LedgerService
from bitrex.domain.accounts import Account, AccountStatus
from bitrex.domain.errors import (
    AccountBlocked,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidToken,
    RateLimited,
    ServiceUnavailable,
    Unauthenticated,
)
from bitrex.domain.events import AggregateType, EventType
from bitrex.domain.identity import RoleCode, User, UserStatus
from bitrex.domain.money import format_money


class AuthService:
    def __init__(
        self,
        *,
        uow: IUnitOfWork,
        clock: IClock,
        ids: IIdGenerator,
        hasher: IPasswordHasher,
        tokens: ITokenService,
        limiter: IRateLimiter,
        ip_hasher: IIpHasher,
        config: AppConfig,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._hasher = hasher
        self._tokens = tokens
        self._limiter = limiter
        self._ip_hasher = ip_hasher
        self._config = config
        self._events = EventRecorder(uow, clock, ids)
        self._ledger = LedgerService(uow, config)

    # --- registration ----------------------------------------------------------------------

    def register(
        self, *, email: str, password: str, display_name: str, client_ip: str | None
    ) -> User:
        self._enforce(
            key=f"register:ip:{client_ip or 'unknown'}",
            limit=limits.REGISTER_IP_LIMIT,
            window=limits.REGISTER_IP_WINDOW_SECONDS,
        )

        normalized_email = validation.normalize_email(email)
        validation.validate_password(password)
        normalized_name = validation.normalize_display_name(display_name)

        if self._uow.users.get_by_email(normalized_email) is not None:
            raise EmailAlreadyRegistered()

        now = self._clock.now()
        user = User(
            id=self._ids.new_id(),
            email=normalized_email,
            password_hash=self._hasher.hash(password),
            display_name=normalized_name,
            status=UserStatus.ACTIVE,
            roles=(RoleCode.USER,),
            created_at=now,
            updated_at=now,
        )
        self._uow.users.add(user)
        self._uow.users.grant_role(user.id, RoleCode.USER, granted_by=None)

        account = Account(
            id=self._ids.new_id(),
            user_id=user.id,
            status=AccountStatus.ACTIVE,
            settlement_asset=self._config.settlement_asset,
            created_at=now,
        )
        self._uow.accounts.add(account)

        plan = self._uow.plans.get_default_plan()
        if plan is None:
            raise ServiceUnavailable("No default plan is provisioned.")

        self._ledger.post_initial_grant(user.id, now)
        self._uow.plans.create_subscription(
            subscription_id=self._ids.new_id(),
            user_id=user.id,
            plan_id=plan.id,
            now=now,
            status="ACTIVE",
        )

        self._events.record(
            event_type=EventType.USER_REGISTERED,
            aggregate_type=AggregateType.USER,
            aggregate_id=user.id,
            user_id=user.id,
            payload={"email": user.email, "displayName": user.display_name},
        )
        self._events.record(
            event_type=EventType.VIRTUAL_BALANCE_CREDITED,
            aggregate_type=AggregateType.ACCOUNT,
            aggregate_id=account.id,
            user_id=user.id,
            payload={
                "amount": format_money(self._config.initial_virtual_balance),
                "asset": self._config.settlement_asset,
            },
        )
        self._events.record(
            event_type=EventType.SUBSCRIPTION_CREATED,
            aggregate_type=AggregateType.SUBSCRIPTION,
            aggregate_id=user.id,
            user_id=user.id,
            payload={"planCode": plan.code},
        )
        return user

    # --- login -----------------------------------------------------------------------------

    def login(
        self,
        *,
        email: str,
        password: str,
        client_ip: str | None,
        user_agent: str | None,
    ) -> AuthenticatedSession:
        normalized_email = email.strip().lower()
        self._enforce(
            key=f"login:ip:{client_ip or 'unknown'}",
            limit=limits.LOGIN_IP_LIMIT,
            window=limits.LOGIN_IP_WINDOW_SECONDS,
        )
        self._enforce(
            key=f"login:email:{normalized_email}",
            limit=limits.LOGIN_EMAIL_LIMIT,
            window=limits.LOGIN_EMAIL_WINDOW_SECONDS,
        )

        user = self._uow.users.get_by_email(normalized_email)
        if user is None:
            # Uniform timing: verify against a dummy hash before failing generically.
            self._hasher.verify(password, self._hasher.hash_dummy())
            raise InvalidCredentials()

        if not self._hasher.verify(password, user.password_hash):
            user.register_failed_login()
            self._uow.users.save(user)
            raise InvalidCredentials()

        if user.status is not UserStatus.ACTIVE:
            raise AccountBlocked()

        now = self._clock.now()
        if self._hasher.needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(password)

        session_id = self._ids.new_id()
        self._uow.sessions.add_session(
            NewSession(
                id=session_id,
                user_id=user.id,
                created_at=now,
                last_used_at=now,
                expires_at=now + timedelta(days=self._config.session_absolute_ttl_days),
                user_agent=(user_agent or "")[:256] or None,
                ip_hash=self._ip_hasher.hash_ip(client_ip),
            )
        )

        refresh_raw = self._tokens.new_refresh_token()
        self._uow.sessions.add_refresh_token(
            NewRefreshToken(
                id=self._ids.new_id(),
                session_id=session_id,
                token_hash=self._tokens.hash_refresh_token(refresh_raw),
                issued_at=now,
                expires_at=now + timedelta(days=self._config.refresh_token_ttl_days),
            )
        )

        user.register_successful_login(now)
        self._uow.users.save(user)

        access_token, expires_in = self._tokens.issue_access_token(
            user_id=user.id,
            session_id=session_id,
            roles=tuple(role.value for role in user.roles),
            now_epoch=int(now.timestamp()),
        )

        self._events.record(
            event_type=EventType.USER_LOGGED_IN,
            aggregate_type=AggregateType.USER,
            aggregate_id=user.id,
            user_id=user.id,
            payload={"sessionId": str(session_id)},
        )
        return AuthenticatedSession(
            user=user,
            access_token=access_token,
            expires_in=expires_in,
            refresh_token=refresh_raw,
        )

    # --- refresh ---------------------------------------------------------------------------

    def refresh(self, *, refresh_token: str | None, client_ip: str | None) -> AuthenticatedSession:
        if not refresh_token:
            raise InvalidToken()

        self._enforce(
            key=f"refresh:ip:{client_ip or 'unknown'}",
            limit=limits.REFRESH_LIMIT,
            window=limits.REFRESH_WINDOW_SECONDS,
        )

        now = self._clock.now()
        record = self._uow.sessions.get_refresh_token(
            self._tokens.hash_refresh_token(refresh_token)
        )
        if record is None or record.expires_at <= now or record.revoked_at is not None:
            raise InvalidToken()

        session = self._uow.sessions.get_session(record.session_id)
        if session is None or session.expires_at <= now or session.revoked_at is not None:
            raise InvalidToken()

        if record.used_at is not None:
            # Reuse of an already rotated token: revoke the whole family and fail closed.
            self._uow.sessions.revoke_session(session.id, now)
            self._uow.sessions.revoke_session_refresh_tokens(session.id, now)
            raise InvalidToken("The refresh token has already been used.")

        user = self._uow.users.get(session.user_id)
        if user is None:
            raise InvalidToken()
        if user.status is not UserStatus.ACTIVE:
            self._uow.sessions.revoke_session(session.id, now)
            self._uow.sessions.revoke_session_refresh_tokens(session.id, now)
            raise AccountBlocked()

        new_refresh_raw = self._tokens.new_refresh_token()
        new_refresh_id = self._ids.new_id()
        self._uow.sessions.add_refresh_token(
            NewRefreshToken(
                id=new_refresh_id,
                session_id=session.id,
                token_hash=self._tokens.hash_refresh_token(new_refresh_raw),
                issued_at=now,
                expires_at=now + timedelta(days=self._config.refresh_token_ttl_days),
            )
        )
        self._uow.sessions.mark_refresh_used(record.id, now, new_refresh_id)
        self._uow.sessions.touch_session(session.id, now)

        access_token, expires_in = self._tokens.issue_access_token(
            user_id=user.id,
            session_id=session.id,
            roles=tuple(role.value for role in user.roles),
            now_epoch=int(now.timestamp()),
        )
        return AuthenticatedSession(
            user=user,
            access_token=access_token,
            expires_in=expires_in,
            refresh_token=new_refresh_raw,
        )

    # --- logout ----------------------------------------------------------------------------

    def logout(self, *, session_id: UUID) -> None:
        now = self._clock.now()
        self._uow.sessions.revoke_session(session_id, now)
        self._uow.sessions.revoke_session_refresh_tokens(session_id, now)
        session = self._uow.sessions.get_session(session_id)
        if session is not None:
            self._events.record(
                event_type=EventType.USER_LOGOUT,
                aggregate_type=AggregateType.SESSION,
                aggregate_id=session_id,
                user_id=session.user_id,
                payload={"sessionId": str(session_id)},
            )

    # --- current user ----------------------------------------------------------------------

    def get_user(self, user_id: UUID) -> User:
        user = self._uow.users.get(user_id)
        if user is None:
            raise Unauthenticated()
        return user

    def touch_activity(self, user: User) -> None:
        """Record authenticated activity at minute granularity (bounded write amplification)."""

        now = self._clock.now()
        if user.last_active_at is None or (now - user.last_active_at) >= timedelta(minutes=1):
            user.last_active_at = now
            user.updated_at = now
            self._uow.users.save(user)

    # --- internals -------------------------------------------------------------------------

    def _enforce(self, *, key: str, limit: int, window: int) -> None:
        allowed, retry_after = self._limiter.check(key=key, limit=limit, window_seconds=window)
        if not allowed:
            raise RateLimited(retry_after_seconds=retry_after)

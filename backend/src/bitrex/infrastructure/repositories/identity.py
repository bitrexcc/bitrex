"""SQLAlchemy repositories for identity: users, sessions, refresh tokens, virtual accounts."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from bitrex.application.ports.repositories import (
    NewRefreshToken,
    NewSession,
    SortKey,
    UserFilter,
)
from bitrex.domain.accounts import Account, AccountStatus
from bitrex.domain.identity import RoleCode, User, UserStatus
from bitrex.domain.sessions import RefreshToken, UserSession
from bitrex.infrastructure.database.models import (
    LedgerAccountModel,
    PositionModel,
    RefreshTokenModel,
    RoleModel,
    SessionModel,
    UserModel,
    UserRoleModel,
)


def _to_user(model: UserModel, roles: Sequence[str]) -> User:
    return User(
        id=model.id,
        email=model.email,
        password_hash=model.password_hash,
        display_name=model.display_name,
        status=UserStatus(model.status),
        roles=tuple(RoleCode(code) for code in roles),
        created_at=model.created_at,
        updated_at=model.updated_at,
        last_active_at=model.last_active_at,
        last_login_at=model.last_login_at,
        blocked_at=model.blocked_at,
        blocked_reason=model.blocked_reason,
        failed_login_count=model.failed_login_count,
        version=model.version,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- reads -----------------------------------------------------------------------------

    def get(self, user_id: UUID) -> User | None:
        model = self._session.get(UserModel, user_id)
        if model is None:
            return None
        return _to_user(model, self._roles_for(user_id))

    def get_by_email(self, email: str) -> User | None:
        model = self._session.scalar(select(UserModel).where(UserModel.email == email.lower()))
        if model is None:
            return None
        return _to_user(model, self._roles_for(model.id))

    def get_many(self, user_ids: Sequence[UUID]) -> dict[UUID, User]:
        if not user_ids:
            return {}
        models = cast(
            list[UserModel],
            list(
                self._session.scalars(
                    select(UserModel).where(UserModel.id.in_(list(user_ids)))
                ).all()
            ),
        )
        roles = self._roles_map([model.id for model in models])
        return {model.id: _to_user(model, roles.get(model.id, ())) for model in models}

    def list_users(self, filters: UserFilter, *, after: SortKey | None, limit: int) -> list[User]:
        statement: Select[tuple[UserModel]] = select(UserModel)

        if filters.q:
            pattern = f"%{filters.q.lower()}%"
            statement = statement.where(
                or_(
                    func.lower(UserModel.email).like(pattern),
                    func.lower(UserModel.display_name).like(pattern),
                )
            )
        if filters.statuses:
            statement = statement.where(
                UserModel.status.in_([status.value for status in filters.statuses])
            )
        if filters.registered_from is not None:
            statement = statement.where(UserModel.created_at >= filters.registered_from)
        if filters.registered_to is not None:
            statement = statement.where(UserModel.created_at < filters.registered_to)
        if filters.has_open_positions is not None:
            open_exists = (
                select(PositionModel.id)
                .where(
                    and_(
                        PositionModel.user_id == UserModel.id,
                        PositionModel.status.in_(["OPEN", "LIQUIDATING"]),
                    )
                )
                .exists()
            )
            statement = statement.where(open_exists if filters.has_open_positions else ~open_exists)
        if after is not None:
            statement = statement.where(
                or_(
                    UserModel.created_at < after[0],
                    and_(UserModel.created_at == after[0], UserModel.id < after[1]),
                )
            )

        statement = statement.order_by(UserModel.created_at.desc(), UserModel.id.desc()).limit(
            limit
        )
        models = cast(list[UserModel], list(self._session.scalars(statement).all()))
        roles = self._roles_map([model.id for model in models])
        return [_to_user(model, roles.get(model.id, ())) for model in models]

    def list_roles(self, user_ids: Sequence[UUID]) -> dict[UUID, tuple[RoleCode, ...]]:
        return {
            user_id: tuple(RoleCode(code) for code in codes)
            for user_id, codes in self._roles_map(list(user_ids)).items()
        }

    # --- writes ----------------------------------------------------------------------------

    def add(self, user: User) -> None:
        self._session.add(
            UserModel(
                id=user.id,
                email=user.email.lower(),
                password_hash=user.password_hash,
                display_name=user.display_name,
                status=user.status.value,
                blocked_at=user.blocked_at,
                blocked_reason=user.blocked_reason,
                failed_login_count=user.failed_login_count,
                last_login_at=user.last_login_at,
                last_active_at=user.last_active_at,
                created_at=user.created_at,
                updated_at=user.updated_at,
                version=user.version,
            )
        )
        self._session.flush()

    def save(self, user: User) -> None:
        model = self._session.get(UserModel, user.id)
        if model is None:  # pragma: no cover - defensive
            raise LookupError("user disappeared between read and write")
        model.email = user.email.lower()
        model.password_hash = user.password_hash
        model.display_name = user.display_name
        model.status = user.status.value
        model.blocked_at = user.blocked_at
        model.blocked_reason = user.blocked_reason
        model.failed_login_count = user.failed_login_count
        model.last_login_at = user.last_login_at
        model.last_active_at = user.last_active_at
        model.updated_at = user.updated_at
        model.version = max(model.version, user.version)
        self._session.flush()

    def grant_role(self, user_id: UUID, role: RoleCode, *, granted_by: UUID | None) -> None:
        role_model = self._session.scalar(select(RoleModel).where(RoleModel.code == role.value))
        if role_model is None:  # pragma: no cover - seeded by migration
            raise LookupError(f"role {role.value} is not seeded")
        existing = self._session.get(UserRoleModel, (user_id, role_model.id))
        now = datetime.now(UTC)
        if existing is None:
            self._session.add(
                UserRoleModel(
                    user_id=user_id,
                    role_id=role_model.id,
                    granted_at=now,
                    granted_by=granted_by,
                )
            )
        else:
            existing.revoked_at = None
            existing.granted_at = now
            existing.granted_by = granted_by
        self._session.flush()

    # --- internals -------------------------------------------------------------------------

    def _roles_for(self, user_id: UUID) -> tuple[str, ...]:
        rows = self._session.execute(
            select(RoleModel.code)
            .join(UserRoleModel, UserRoleModel.role_id == RoleModel.id)
            .where(UserRoleModel.user_id == user_id, UserRoleModel.revoked_at.is_(None))
        ).scalars()
        return tuple(rows.all())

    def _roles_map(self, user_ids: Sequence[UUID]) -> dict[UUID, tuple[str, ...]]:
        if not user_ids:
            return {}
        rows = self._session.execute(
            select(UserRoleModel.user_id, RoleModel.code)
            .join(RoleModel, RoleModel.id == UserRoleModel.role_id)
            .where(
                UserRoleModel.user_id.in_(list(user_ids)),
                UserRoleModel.revoked_at.is_(None),
            )
        ).all()
        grouped: dict[UUID, list[str]] = {}
        for user_id, code in rows:
            grouped.setdefault(user_id, []).append(code)
        return {user_id: tuple(codes) for user_id, codes in grouped.items()}


class SqlAlchemySessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_session(self, session: NewSession) -> None:
        self._session.add(
            SessionModel(
                id=session.id,
                user_id=session.user_id,
                user_agent=session.user_agent,
                ip_hash=session.ip_hash,
                created_at=session.created_at,
                last_used_at=session.last_used_at,
                expires_at=session.expires_at,
            )
        )
        self._session.flush()

    def get_session(self, session_id: UUID) -> UserSession | None:
        model = self._session.get(SessionModel, session_id)
        if model is None:
            return None
        return UserSession(
            id=model.id,
            user_id=model.user_id,
            created_at=model.created_at,
            last_used_at=model.last_used_at,
            expires_at=model.expires_at,
            revoked_at=model.revoked_at,
            user_agent=model.user_agent,
            ip_hash=model.ip_hash,
        )

    def touch_session(self, session_id: UUID, now: datetime) -> None:
        model = self._session.get(SessionModel, session_id)
        if model is not None:
            model.last_used_at = now

    def revoke_session(self, session_id: UUID, now: datetime) -> None:
        model = self._session.get(SessionModel, session_id)
        if model is not None and model.revoked_at is None:
            model.revoked_at = now

    def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        models = self._session.scalars(
            select(SessionModel).where(
                SessionModel.user_id == user_id, SessionModel.revoked_at.is_(None)
            )
        ).all()
        for model in models:
            model.revoked_at = now

    def add_refresh_token(self, token: NewRefreshToken) -> None:
        self._session.add(
            RefreshTokenModel(
                id=token.id,
                session_id=token.session_id,
                token_hash=token.token_hash,
                issued_at=token.issued_at,
                expires_at=token.expires_at,
            )
        )
        self._session.flush()

    def get_refresh_token(self, token_hash: str) -> RefreshToken | None:
        model = self._session.scalar(
            select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
        )
        if model is None:
            return None
        return RefreshToken(
            id=model.id,
            session_id=model.session_id,
            token_hash=model.token_hash,
            issued_at=model.issued_at,
            expires_at=model.expires_at,
            used_at=model.used_at,
            revoked_at=model.revoked_at,
            replaced_by_id=model.replaced_by_id,
        )

    def mark_refresh_used(self, token_id: UUID, now: datetime, replaced_by_id: UUID | None) -> None:
        model = self._session.get(RefreshTokenModel, token_id)
        if model is not None:
            model.used_at = now
            model.replaced_by_id = replaced_by_id

    def revoke_refresh_token(self, token_id: UUID, now: datetime) -> None:
        model = self._session.get(RefreshTokenModel, token_id)
        if model is not None and model.revoked_at is None:
            model.revoked_at = now

    def revoke_session_refresh_tokens(self, session_id: UUID, now: datetime) -> None:
        models = self._session.scalars(
            select(RefreshTokenModel).where(
                RefreshTokenModel.session_id == session_id,
                RefreshTokenModel.revoked_at.is_(None),
            )
        ).all()
        for model in models:
            model.revoked_at = now


class SqlAlchemyAccountRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, account: Account) -> None:
        self._session.add(
            LedgerAccountModel(
                id=account.id,
                owner_type="USER",
                user_id=account.user_id,
                account_type="COLLATERAL",
                asset=account.settlement_asset,
                created_at=account.created_at,
                is_active=account.status is AccountStatus.ACTIVE,
            )
        )
        self._session.flush()

    def get_for_user(self, user_id: UUID) -> Account | None:
        model = self._session.scalar(
            select(LedgerAccountModel).where(
                LedgerAccountModel.user_id == user_id,
                LedgerAccountModel.owner_type == "USER",
                LedgerAccountModel.account_type == "COLLATERAL",
            )
        )
        if model is None:
            return None
        return Account(
            id=model.id,
            user_id=user_id,
            status=AccountStatus.ACTIVE if model.is_active else AccountStatus.FROZEN,
            settlement_asset=model.asset,
            created_at=model.created_at,
        )


def new_account_id() -> UUID:
    return uuid4()

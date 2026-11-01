"""SQLAlchemy repositories for plans, plan features, subscriptions and feature flags.

Flags are database rows — never environment variables, never hardcoded booleans. A missing flag
resolves to its declared default by the entitlement service, which is why flags store both
``enabled`` and ``default_enabled``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from bitrex.domain.operations import FeatureFlag
from bitrex.domain.subscriptions import (
    Plan,
    PlanFeature,
    Subscription,
    SubscriptionStatus,
)
from bitrex.infrastructure.database.models import (
    FeatureFlagModel,
    PlanFeatureModel,
    PlanModel,
    SubscriptionModel,
)


class _PlanAssembler:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._features: dict[UUID, tuple[PlanFeature, ...]] = {}

    def assemble(self, model: PlanModel) -> Plan:
        features = self._features.get(model.id)
        if features is None:
            rows = self._session.execute(
                select(
                    PlanFeatureModel.feature_key,
                    PlanFeatureModel.limit_value,
                    PlanFeatureModel.limit_unit,
                ).where(PlanFeatureModel.plan_id == model.id)
            ).all()
            features = tuple(
                PlanFeature(feature_key=key, limit_value=limit, limit_unit=unit)
                for key, limit, unit in rows
            )
            self._features[model.id] = features
        return Plan(
            id=model.id,
            code=model.code,
            name=model.name,
            description=model.description,
            is_default=model.is_default,
            is_active=model.is_active,
            features=features,
        )


class SqlAlchemyPlanRepository:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._assembler = _PlanAssembler(session)

    def list_plans(self) -> list[Plan]:
        models = self._session.scalars(select(PlanModel).order_by(PlanModel.code.asc())).all()
        return [self._assembler.assemble(model) for model in models]

    def get_plan(self, plan_id: UUID) -> Plan | None:
        model = self._session.get(PlanModel, plan_id)
        return self._assembler.assemble(model) if model is not None else None

    def get_default_plan(self) -> Plan | None:
        model = self._session.scalar(
            select(PlanModel).where(PlanModel.is_default.is_(True), PlanModel.is_active.is_(True))
        )
        return self._assembler.assemble(model) if model is not None else None

    def feature_keys_for_plan(self, plan_id: UUID) -> set[str]:
        rows = self._session.execute(
            select(PlanFeatureModel.feature_key).where(PlanFeatureModel.plan_id == plan_id)
        ).scalars()
        return set(rows.all())

    def get_active_subscription(self, user_id: UUID) -> Subscription | None:
        model = self._session.scalar(
            select(SubscriptionModel).where(
                SubscriptionModel.user_id == user_id,
                SubscriptionModel.status == SubscriptionStatus.ACTIVE.value,
            )
        )
        if model is None:
            return None
        plan_model = self._session.get(PlanModel, model.plan_id)
        if plan_model is None:  # pragma: no cover - FK guarantees existence
            return None
        return Subscription(
            id=model.id,
            user_id=model.user_id,
            plan=self._assembler.assemble(plan_model),
            status=SubscriptionStatus(model.status),
            started_at=model.started_at,
            current_period_end=model.current_period_end,
            canceled_at=model.canceled_at,
        )

    def create_subscription(
        self,
        *,
        subscription_id: UUID,
        user_id: UUID,
        plan_id: UUID,
        now: datetime,
        status: str,
    ) -> Subscription:
        self._session.add(
            SubscriptionModel(
                id=subscription_id,
                user_id=user_id,
                plan_id=plan_id,
                status=status,
                started_at=now,
                current_period_end=None,
                canceled_at=None,
                created_at=now,
                updated_at=now,
            )
        )
        self._session.flush()
        plan_model = self._session.get(PlanModel, plan_id)
        if plan_model is None:  # pragma: no cover - FK guarantees existence
            raise LookupError("subscription references a missing plan")
        return Subscription(
            id=subscription_id,
            user_id=user_id,
            plan=self._assembler.assemble(plan_model),
            status=SubscriptionStatus(status),
            started_at=now,
            current_period_end=None,
            canceled_at=None,
        )


class SqlAlchemyFeatureFlagRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_flags(self) -> list[FeatureFlag]:
        models = self._session.scalars(
            select(FeatureFlagModel).order_by(FeatureFlagModel.key.asc())
        ).all()
        return [self._to_domain(model) for model in models]

    def get(self, key: str) -> FeatureFlag | None:
        model = self._session.get(FeatureFlagModel, key)
        return self._to_domain(model) if model is not None else None

    def update(
        self, key: str, *, enabled: bool, updated_by: UUID | None, now: datetime
    ) -> FeatureFlag | None:
        model = self._session.get(FeatureFlagModel, key)
        if model is None:
            return None
        model.enabled = enabled
        model.updated_by = updated_by
        model.updated_at = now
        self._session.flush()
        return self._to_domain(model)

    @staticmethod
    def _to_domain(model: FeatureFlagModel) -> FeatureFlag:
        return FeatureFlag(
            key=model.key,
            description=model.description,
            enabled=model.enabled,
            default_enabled=model.default_enabled,
            updated_at=model.updated_at,
            updated_by=model.updated_by,
        )


def utcnow() -> datetime:
    return datetime.now(UTC)


def zero() -> Decimal:
    return Decimal(0)

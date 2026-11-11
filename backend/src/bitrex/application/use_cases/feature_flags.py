"""Feature-flag reads, the audited admin update, and the safe-default gate (ADR-019).

Event payload schema ``feature_flag.changed`` version 1 (documented here with its implementation,
per ``docs/ARCHITECTURE.md`` section 5.6):

    {"key": str, "oldEnabled": bool, "newEnabled": bool,
     "version": int, "reason": str, "actorId": str}

No password, token, cookie, or secret is ever placed in a payload, an admin action, or a log line.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from bitrex.application.dto import AdminAction, FlagChangeResult, OffsetPage, RequestContext
from bitrex.application.ports import (
    IAdminActionRepository,
    IClock,
    IEntitlementService,
    IEventStore,
    IFeatureFlagRepository,
    IIdGenerator,
    IUnitOfWork,
    IUserRepository,
)
from bitrex.domain.entities import ADMIN_ROLE, FeatureFlag
from bitrex.domain.events import make_event
from bitrex.domain.exceptions import (
    EntitlementRequired,
    Forbidden,
    NotFound,
    Unauthenticated,
    ValidationError,
)

#: The only admin feature key in the contract (``docs/API.md`` section 9.1).
ADMIN_FEATURE_KEY: Final[str] = "admin.access"


@dataclass(frozen=True, slots=True)
class UpdateFeatureFlagCommand:
    key: str
    enabled: bool
    reason: str
    expected_version: int
    context: RequestContext


def _validate_reason(reason: str) -> None:
    if not 5 <= len(reason) <= 500:
        raise ValidationError(
            "A feature flag change requires a reason of 5-500 characters.",
            details=[{"field": "reason", "issue": "length"}],
        )


class ListFeatureFlags:
    """``GET /api/admin/feature-flags``.

    Admin authorization is enforced by the route dependency, not by this query.
    """

    def __init__(self, *, flags: IFeatureFlagRepository) -> None:
        self._flags = flags

    async def execute(self, *, page: int = 1, page_size: int = 20) -> OffsetPage[FeatureFlag]:
        all_flags = list(await self._flags.list())
        start = (page - 1) * page_size
        items = tuple(all_flags[start : start + page_size])
        total = len(all_flags)
        return OffsetPage(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
            has_next=start + len(items) < total,
        )


class FeatureGate:
    """Safe-default evaluation. ADR-019: an unknown/unreadable flag must not grant a capability."""

    def __init__(self, *, flags: IFeatureFlagRepository) -> None:
        self._flags = flags

    async def is_enabled(self, key: str, *, default: bool = False) -> bool:
        try:
            flag = await self._flags.get(key)
        except Exception:
            # Lookup failure fails closed. The exception is not swallowed into an "allow".
            return default
        if flag is None:
            return default
        return flag.effective


class UpdateFeatureFlag:
    """``PATCH /api/admin/feature-flags/{key}`` (``docs/API.md`` section 10.12).

    The full mandated use-case order is implemented: authorize, entitlement, account status, load,
    domain invariant, persist in one unit of work, append the event in that same transaction,
    return.
    """

    def __init__(
        self,
        *,
        users: IUserRepository,
        entitlements: IEntitlementService,
        flags: IFeatureFlagRepository,
        events: IEventStore,
        admin_actions: IAdminActionRepository,
        unit_of_work: IUnitOfWork,
        clock: IClock,
        ids: IIdGenerator,
    ) -> None:
        self._users = users
        self._entitlements = entitlements
        self._flags = flags
        self._events = events
        self._admin_actions = admin_actions
        self._uow = unit_of_work
        self._clock = clock
        self._ids = ids

    async def execute(self, command: UpdateFeatureFlagCommand) -> FlagChangeResult:
        context = command.context
        _validate_reason(command.reason)

        # 1. Authorize. Caller identity is already authenticated by Presentation; the admin role
        #    is re-checked here server-side and fails closed.
        actor = await self._users.get(context.actor_id)
        if actor is None:
            raise Unauthenticated()
        if not actor.has_role(ADMIN_ROLE):
            raise Forbidden("Admin role required.")

        # 2. Entitlement (ADR-018): call happens even though free currently grants everything.
        decision = await self._entitlements.check(actor.user_id, ADMIN_FEATURE_KEY)
        if not decision.allowed:
            raise EntitlementRequired(decision.reason)

        # 3. Account status, evaluated independently of the entitlement decision.
        actor.require_active()

        # 4. Load aggregate.
        current = await self._flags.get(command.key)
        if current is None:
            raise NotFound("Feature flag not found.")

        # 5. Domain invariant (optimistic concurrency, version increment).
        updated = current.with_value(
            command.enabled,
            expected_version=command.expected_version,
            actor_id=actor.user_id,
            occurred_at=self._clock.now(),
        )

        # 6/7. Persist state + audit + event in ONE transaction.
        action = AdminAction(
            action_id=self._ids.new_id(),
            actor_id=actor.user_id,
            action="feature_flag.changed",
            target_type="feature_flag",
            target_id=command.key,
            outcome="success",
            occurred_at=self._clock.now(),
            correlation_id=context.correlation_id,
            reason=command.reason,
            actor_email=context.actor_email,
        )
        event = make_event(
            event_id=self._ids.new_id(),
            event_type="feature_flag.changed",
            aggregate_type="feature_flag",
            aggregate_id=command.key,
            occurred_at=self._clock.now(),
            correlation_id=context.correlation_id,
            user_id=actor.user_id,
            deduplication_key=f"{context.correlation_id}:feature_flag.changed",
            payload={
                "key": command.key,
                "oldEnabled": current.enabled,
                "newEnabled": updated.enabled,
                "version": updated.version,
                "reason": command.reason,
                "actorId": actor.user_id,
            },
        )

        await self._uow.begin()
        try:
            await self._flags.save(updated, expected_version=command.expected_version)
            await self._admin_actions.append(action)
            await self._events.append((event,))
            await self._uow.commit()
        except Exception:
            await self._uow.rollback()
            raise

        # 8. Result DTO.
        return FlagChangeResult(flag=updated, action=action, event_id=event.event_id)

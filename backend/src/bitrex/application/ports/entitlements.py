"""Entitlement service port (ADR-0018).

``check`` is invoked by premium-capable use cases **before** execution. It resolves plan features and
feature flags from the database; the initial free plan grants every implemented feature, but the check
still runs (and still returns a decision with its source and reason).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from bitrex.domain.entitlements import EntitlementDecision


class IEntitlementService(Protocol):
    def check(self, user_id: UUID, feature_key: str) -> EntitlementDecision: ...

    def list_decisions(self, user_id: UUID) -> Sequence[EntitlementDecision]: ...

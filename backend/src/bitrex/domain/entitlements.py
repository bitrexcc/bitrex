"""Entitlement vocabulary.

An entitlement decision answers exactly one question: *does this user's plan grant this feature?* It
is not authentication, not authorization, not account status, and not a risk check. Those gates stay
independent (ADR-0018).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class EntitlementSource(StrEnum):
    PLAN = "PLAN"
    FLAG = "FLAG"
    DEFAULT = "DEFAULT"


@dataclass(frozen=True, slots=True)
class EntitlementDecision:
    feature_key: str
    allowed: bool
    source: EntitlementSource
    reason: str | None = None


class FeatureKey:
    """Premium-capable feature keys named in the API contract."""

    ADVANCED_ORDER_TYPES = "orders.advanced_types"
    FULL_POSITION_CLOSE = "positions.full_close"


class FlagKey:
    """Database-backed feature flags (never env-var toggles for product behaviour)."""

    TRADING_MARKET_ORDERS = "trading.market_orders"
    TRADING_LIMIT_ORDERS = "trading.limit_orders"
    TRADING_STOP_ORDERS = "trading.stop_orders"
    TRADING_TAKE_PROFIT_ORDERS = "trading.take_profit_orders"
    POSITIONS_FULL_CLOSE = FeatureKey.FULL_POSITION_CLOSE
    ORDERS_ADVANCED_TYPES = FeatureKey.ADVANCED_ORDER_TYPES


#: Every feature key the platform can resolve, in a stable display order.
IMPLEMENTED_FEATURE_KEYS: tuple[str, ...] = (
    FeatureKey.ADVANCED_ORDER_TYPES,
    FeatureKey.FULL_POSITION_CLOSE,
    FlagKey.TRADING_MARKET_ORDERS,
    FlagKey.TRADING_LIMIT_ORDERS,
    FlagKey.TRADING_STOP_ORDERS,
    FlagKey.TRADING_TAKE_PROFIT_ORDERS,
)

#: Order types that require the advanced-orders entitlement (stop / take-profit families).
ADVANCED_ORDER_TYPE_VALUES = frozenset(
    {"STOP_MARKET", "STOP_LIMIT", "TAKE_PROFIT_MARKET", "TAKE_PROFIT_LIMIT"}
)

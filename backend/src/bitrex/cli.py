"""Operator command line: administrative bootstrap and ledger integrity audit.

This is *operational tooling*, not an application layer: it wires the real composition root and calls
the same repositories the API uses. It deliberately exposes no HTTP surface and is never imported by
``domain``, ``application``, or ``presentation``.

Usage::

    uv run bitrex grant-admin --email admin@example.com
    uv run bitrex audit-ledger
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal

from sqlalchemy import text

from bitrex.domain.identity import RoleCode
from bitrex.presentation.composition import build_container, get_settings


def _grant_admin(email: str) -> int:
    container = build_container(get_settings())
    with container.new_uow() as uow:
        user = uow.users.get_by_email(email.strip().lower())
        if user is None:
            print(f"No user with email {email!r}. Register the account first.")
            return 1
        uow.users.grant_role(user.id, RoleCode.ADMIN, granted_by=None)
        uow.commit()
    print(f"Granted ADMIN to {email}.")
    return 0


def _audit_ledger() -> int:
    """Verify the accounting invariants the ledger claims to hold.

    1. Every transaction balances to exactly zero.
    2. Every projection row equals the sum of its account's entries.
    """

    container = build_container(get_settings())
    failures = 0
    with container.engine.connect() as connection:
        unbalanced = connection.execute(
            text(
                "SELECT transaction_id, SUM(amount) AS total FROM ledger_entries "
                "GROUP BY transaction_id HAVING SUM(amount) <> 0"
            )
        ).all()
        for row in unbalanced:
            failures += 1
            print(f"UNBALANCED transaction {row.transaction_id}: {row.total}")

        drifted = connection.execute(
            text(
                "SELECT b.account_id, b.balance, COALESCE(SUM(e.amount), 0) AS expected "
                "FROM ledger_balances b "
                "LEFT JOIN ledger_entries e ON e.account_id = b.account_id "
                "GROUP BY b.account_id, b.balance "
                "HAVING b.balance <> COALESCE(SUM(e.amount), 0)"
            )
        ).all()
        for row in drifted:
            failures += 1
            print(
                f"DRIFTED projection for account {row.account_id}: "
                f"stored {Decimal(row.balance)} vs entries {Decimal(row.expected)}"
            )

        counted = connection.execute(text("SELECT COUNT(*) FROM ledger_entries")).scalar_one()

    if failures:
        print(f"Ledger audit FAILED with {failures} problem(s).")
        return 1

    print(f"Ledger audit OK: {counted} entries, all transactions balanced, projections in sync.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bitrex", description="Bitrex operator commands.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    grant = subparsers.add_parser("grant-admin", help="Grant the ADMIN role to a registered user.")
    grant.add_argument("--email", required=True, help="Email of an existing account.")

    subparsers.add_parser("audit-ledger", help="Verify ledger balance and projection integrity.")

    args = parser.parse_args(argv)
    if args.command == "grant-admin":
        return _grant_admin(args.email)
    return _audit_ledger()


if __name__ == "__main__":
    sys.exit(main())

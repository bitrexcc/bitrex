# Migrations

Alembic manages the schema. The initial revision (`versions/*_initial_schema.py`) creates every table
the implemented features use — nothing is pre-created "for later" — plus the constraining database
objects that make the guarantees real:

- append-only triggers on `ledger_entries`, `fills`, `events`, `admin_actions`
  (`bitrex_forbid_mutation`);
- a **deferred** constraint trigger asserting every ledger transaction sums to exactly zero;
- `NUMERIC(38,18)` money columns, partial unique indexes (one open position per user+instrument, one
  default plan, one active subscription, idempotency keys), and `CHECK` constraints for every
  status/enum column.

Layout:

```text
migrations/
├── env.py           # Alembic environment (sync engine, imports Base.metadata, no app config)
├── script.py.mako
├── alembic.ini      # lives at backend/ (uv run alembic ...)
└── versions/
    └── e7323f524f69_initial_schema.py
```

## Reference data

The initial revision also seeds reference data: `USER`/`ADMIN` roles, the `FREE` plan with every
implemented feature key, the database-backed feature flags, and three instruments
(`BTCUSDT`, `ETHUSDT`, `SOLUSDT`) with their precision and risk parameters. The statements are
idempotent (`ON CONFLICT DO NOTHING`), so re-running the revision on a populated database is safe.

This deviates from the earlier note that seeding belongs in a separate script: seeding inline keeps the
schema and the reference data it depends on versioned together, and the repository has no separate
bootstrap service. If the maintainers prefer a standalone seed command, move the statements into one
idempotent `bitrex seed` command and drop them here in a follow-up revision.

## Rules

- One linear history; revisions are immutable once applied.
- PostgreSQL only. Tests must not run migrations against SQLite.
- Generate with `uv run alembic revision --autogenerate -m "..."`, then **read and correct** the
  output: autogenerate misses `CHECK` constraints, triggers, grants, partial indexes, and
  `NUMERIC(38,18)` intent.
- Financial and append-only tables ship with their constraining triggers/grants in the same revision
  as the table — never "hardened later".
- Destructive changes use add/backfill/switch/drop steps with a documented rollback.
- `bitrex audit-ledger` re-verifies balance and projection integrity after any manual intervention.

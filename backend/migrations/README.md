# Migrations

Alembic will manage schema migrations once persistence work begins. **This directory is intentionally
empty of revisions**: the schema in [`../../docs/DATABASE.md`](../../docs/DATABASE.md) is a design
document, not an instruction to create the entire database up front.

Planned layout when the first migration is authored:

```text
migrations/
├── env.py           # Alembic environment (sync engine, target metadata, no app config leakage)
├── script.py.mako
├── alembic.ini      # lives at backend/ (uv run alembic ...)
└── versions/
    └── <revision>_create_<tables>.py
```

Rules:

- One linear history; revisions are immutable once applied.
- PostgreSQL only. Tests must not run migrations against SQLite.
- Generate with `uv run alembic revision --autogenerate -m "..."`, then **read and correct** the
  output: autogenerate misses `CHECK` constraints, triggers, grants, partial indexes, and
  `NUMERIC(38,18)` intent.
- Financial and append-only tables ship with their constraining triggers/grants in the same revision
  as the table — never "hardened later".
- Destructive changes use add/backfill/switch/drop steps with a documented rollback.
- Seed data (roles, default plan, feature flags) belongs in an idempotent, audited script — not in a
  schema revision.
- Author only the tables the current feature needs. Do not pre-create the whole proposed schema.

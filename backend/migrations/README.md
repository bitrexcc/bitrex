# Migrations (Alembic)

**No migrations exist.** `versions/` is empty, and no table from `docs/DATABASE.md` has been created.

This is deliberate. The proposed schema is a design document; migrations are authored per feature, when
that feature is implemented — not as one giant revision for the whole schema.

## When migrations are introduced

Alembic is already a declared dependency in `pyproject.toml`. The first feature that needs persistence
initialises it:

```bash
cd backend
uv run alembic init migrations        # only if not already initialised
uv run alembic revision --autogenerate -m "add users table"
uv run alembic upgrade head
```

`alembic.ini` and `migrations/env.py` are created at that point and committed. Until then,
`alembic upgrade head` is a no-op and there is nothing to configure.

## Rules

1. **One logical change per revision.** Schema changes and seed data changes are separate revisions.
2. **Review autogenerate output by hand.** Constraint names, `CHECK` constraints, partial indexes,
   triggers, and append-only enforcement are not reliably generated.
3. **`downgrade()` must work**, or the revision carries a reviewed comment explaining why it is
   irreversible.
4. **Never edit an applied revision.** Add a new one.
5. **Never `downgrade base`** against a database that matters.
6. **Expand/contract** for breaking changes: add → backfill → dual-write → switch reads → remove, in
   separate revisions.
7. **Concurrent index creation** on a populated table needs `CREATE INDEX CONCURRENTLY`, which cannot run
   inside a transaction. Use an autocommit block and document it.
8. **Seeds** (roles, the `free` plan, default feature flags) are idempotent data migrations.
9. Integration tests run against a real PostgreSQL instance, never SQLite — constraint and trigger
   behavior is part of what is being tested.

## Tables are not created yet

Do not create migrations for the full proposed schema. See `../docs/DATABASE.md` §9 and §13.

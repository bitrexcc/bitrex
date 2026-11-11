"""Integration tests.

API-surface tests here use an in-process ASGI transport (no network, no database). Database
integration tests are intentionally absent until PostgreSQL is available and a migration exists;
``docs/DEVELOPMENT.md`` forbids substituting SQLite for PostgreSQL constraint/trigger behavior.
"""

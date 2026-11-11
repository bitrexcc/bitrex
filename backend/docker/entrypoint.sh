#!/bin/sh
# Bitrex backend container entrypoint.
#
# 1. Waits for PostgreSQL and applies the Alembic migrations (`alembic upgrade head`).
# 2. `exec`s the container command, so uvicorn becomes PID 1 and receives SIGTERM directly.
#
# Migration retries exist because `depends_on: condition: service_healthy` is not available to every
# orchestrator (and is not honoured by a plain `docker run`). A crash-looping container that never
# explains itself is worse than one that retries for a minute and then fails loudly.
#
# Set BITREX_RUN_MIGRATIONS=false to skip step 1 — useful when several replicas share one database
# and migrations are applied once, separately.

set -eu

if [ "${BITREX_RUN_MIGRATIONS:-true}" = "true" ]; then
    if [ -z "${BITREX_DATABASE_URL:-}" ]; then
        echo "[entrypoint] BITREX_DATABASE_URL is not set; cannot apply migrations" >&2
        exit 1
    fi

    max_attempts="${BITREX_MIGRATION_MAX_ATTEMPTS:-30}"
    attempt=1

    while :; do
        echo "[entrypoint] applying migrations (attempt ${attempt}/${max_attempts})"
        if alembic upgrade head; then
            echo "[entrypoint] migrations are up to date"
            break
        fi

        if [ "${attempt}" -ge "${max_attempts}" ]; then
            echo "[entrypoint] migrations failed after ${attempt} attempts; giving up" >&2
            exit 1
        fi

        attempt=$((attempt + 1))
        sleep 2
    done
fi

echo "[entrypoint] starting: $*"
exec "$@"

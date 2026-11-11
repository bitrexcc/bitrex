# syntax=docker/dockerfile:1
#
# Bitrex backend image.
#
# Serves the documented ASGI app (`bitrex.presentation.app:app`) on port 8000 and applies the
# Alembic migrations before handing control to uvicorn (see `docker/entrypoint.sh`).
#
# Build from the repository root:
#     docker build -t bitrex-backend ./backend
#
# The image contains no secrets. Every setting arrives as a `BITREX_*` environment variable at
# run time; `backend/.env.example` documents the full set.

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# Unprivileged runtime user. Nothing in this image needs to write outside /tmp.
RUN groupadd --system --gid 1001 bitrex \
    && useradd --system --uid 1001 --gid bitrex --create-home bitrex

# Dependencies first so the layer caches independently of source edits.
# `psycopg[binary]` ships prebuilt wheels, so no libpq/compiler toolchain is required.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

# Migrations and their configuration are needed at start-up, not at build time.
COPY alembic.ini ./
COPY migrations ./migrations
COPY docker/entrypoint.sh /usr/local/bin/bitrex-entrypoint
RUN chmod 0755 /usr/local/bin/bitrex-entrypoint

USER bitrex

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/bitrex-entrypoint"]
CMD ["uvicorn", "bitrex.presentation.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

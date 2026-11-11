# Deploying Bitrex (Docker / Portainer)

Bitrex is a **paper-trading simulator**. Everything in this stack is virtual: no real money, no real
exchange orders, no deposits or withdrawals. Running it does not put funds at risk — and it must not
be presented as a real broker or exchange.

---

## What the stack contains

| Service | Image | Port | Purpose |
| --- | --- | --- | --- |
| `db` | `postgres:16-alpine` | not published | Authoritative storage. Ledger rows are append-only. |
| `backend` | built from `./backend` | `8000` | FastAPI app (`bitrex.presentation.app:app`) + Alembic migrations on start-up. |
| `frontend` | built from `./frontend` | `3000` | Next.js UI (`next start`). |

Data lives in the named volume `bitrex-pgdata`. Removing the stack with `docker compose down`
keeps it; `docker compose down -v` **destroys all accounts and ledger history**.

---

## Portainer

1. **Stacks → Add stack → Repository.**
2. Repository URL: `https://github.com/bitrexcc/bitrex.git`, branch `main`.
3. Compose path: `docker-compose.yml`.
4. Under **Environment variables**, add the values from `.env.example` in this repository. At
   minimum, replace these four:

   | Variable | What to put there |
   | --- | --- |
   | `POSTGRES_PASSWORD` | A strong, URL-safe password (letters, digits, `- _ .`). |
   | `BITREX_JWT_SECRET` | `openssl rand -hex 32` |
   | `BITREX_SESSION_IP_HASH_SECRET` | `openssl rand -hex 32` |
   | `BITREX_CORS_ORIGINS` | The browser origin of the UI, e.g. `https://bitrex.example.com`. |
   | `PUBLIC_API_BASE_URL` | The browser-reachable API URL, e.g. `https://bitrex.example.com/api`. |

5. **Deploy the stack.** The first build takes a few minutes (Python wheels, then `npm ci` and
   `next build`).

### Two things that surprise people

**`PUBLIC_API_BASE_URL` is a build argument, not a runtime setting.** `NEXT_PUBLIC_*` values are
compiled into the JavaScript bundle. The backend cannot change it at run time, and the value must be
reachable **from the user's browser**, not from inside the Docker network — `http://backend:8000`
will not work. Changing it means rebuilding the frontend image:

```bash
docker compose up --build -d frontend
```

**`BITREX_REFRESH_COOKIE_SECURE=true` needs HTTPS.** The backend refuses to start in production
without it, and browsers silently discard `Secure` cookies over plain HTTP — login would appear to
work while the session never refreshes. Put TLS in front (Portainer's own TLS termination, or Caddy
/ Traefik / nginx). For a throwaway plain-HTTP trial only, set `BITREX_ENV=development` and
`BITREX_REFRESH_COOKIE_SECURE=false`, and accept that this is not a production posture.

---

## Local run

```bash
cp .env.example .env          # then edit the secrets
docker compose up --build
```

- UI: <http://localhost:3000>
- API docs: <http://localhost:8000/api/docs>
- OpenAPI: <http://localhost:8000/api/openapi.json>

## First-run: create an administrator

Registration through the UI creates a normal user. The `ADMIN` role is granted deliberately, from
the command line, never through the API:

```bash
docker compose exec backend bitrex grant-admin --email you@example.com
```

Verify the ledger invariants at any time:

```bash
docker compose exec backend bitrex audit-ledger
```

Both commands are the documented operator tooling in `backend/src/bitrex/cli.py`; they are not HTTP
endpoints.

## Operations

```bash
docker compose logs -f backend      # application log
docker compose ps                   # health status per service
docker compose exec backend alembic current    # applied migration
docker compose exec db psql -U bitrex -d bitrex -c '\dt'
```

The backend container applies `alembic upgrade head` on start, retrying for up to 60 seconds while
PostgreSQL comes up. Set `BITREX_RUN_MIGRATIONS=false` when running several backend replicas so only
one of them migrates.

## Backups

The database is the only stateful component:

```bash
docker compose exec -T db pg_dump -U bitrex -d bitrex | gzip > bitrex-$(date +%F).sql.gz
```

Restore into a fresh volume with `gunzip -c … | docker compose exec -T db psql -U bitrex -d bitrex`.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Backend exits immediately, log says `BITREX_JWT_SECRET must be a strong, non-placeholder secret` | Placeholder secret still in place, or shorter than 32 characters. |
| `BITREX_DATABASE_URL must not point at localhost in production` | `POSTGRES_*` was overridden to point at `localhost`; the host must be the `db` service. |
| Frontend loads but every request fails | `PUBLIC_API_BASE_URL` was baked wrong, or `BITREX_CORS_ORIGINS` does not include the UI origin. |
| Login succeeds, session dies on refresh | `BITREX_REFRESH_COOKIE_SECURE=true` over plain HTTP. See above. |
| `migrations failed after N attempts` | PostgreSQL never became reachable — check `docker compose logs db` and `POSTGRES_PASSWORD`. |

---

## Verification status

Be precise about what has and has not been proven for this stack.

**Backend** (run locally, Python 3.13, against the merged `main` tree):

- `ruff check .` — clean.
- `mypy` strict over `src`, `tools`, `tests` — clean, 97 source files.
- `pytest` — **42 passed, 27 errors**. Every error is `psycopg.OperationalError`: the integration
  suite needs a live PostgreSQL. That is the gap this stack closes, not a code defect.
- The container's exact target imports and builds: `bitrex.presentation.app:app` → a `FastAPI`
  instance with 39 routes and `openapi_url == "/api/openapi.json"`, which is the URL the backend
  healthcheck probes.
- Production validation was exercised with placeholder secrets and correctly refused to start,
  reporting all four problems at once.

**Frontend** (same inputs the image builds from, run outside the image):

- `npm ci` — 529 packages, clean.
- `next build` — succeeded in 40 s, 23 routes, TypeScript check passed.
- `next start` — served `HTTP 200`; `/login` rendered `<title>Bitrex — crypto futures paper
  trading</title>`.
- `vitest run` — 27 tests passed in 6 files. `eslint .` — clean.

**Not verified here:**

- Neither image was built and the stack was never booted: this environment has no running Docker
  daemon. Treat the first `docker compose up --build` as the real smoke test.
- The frontend has not been exercised against a live backend, so the browser-to-API path
  (`PUBLIC_API_BASE_URL`, CORS, refresh-cookie flow) is still untested end-to-end.

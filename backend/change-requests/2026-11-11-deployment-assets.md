# Change request: deployment assets for a self-hosted (Docker / Portainer) stack

- Requester: Person A (backend)
- Date: 2026-11-11
- Affected contract: none — no API endpoint, field, error code, environment variable name, or
  database column is added or changed.
- Files created outside `backend/`: see "Impact" below.
- Authorization: the repository owner explicitly instructed, in session, that the merged code must
  be runnable on Portainer on their own server. That instruction is the agreement this request
  records; nothing here is a unilateral contract change.

## Current documented behaviour

`docs/DEVELOPMENT.md` describes running the backend and frontend from a checkout. No deployment
artifact exists anywhere in the repository: there is no `Dockerfile`, no compose file, and no
published-image workflow on any branch. `AGENTS.md` §2 reserves root configuration for the
foundation/human maintainers, and §4 forbids adding an infrastructure component that is not already
declared in the stack or explicitly approved.

PostgreSQL is already the declared datastore (ADR-0001, `docs/DATABASE.md`), so no new service is
introduced — only a way to run the existing three processes.

## Proposed change

Add build/deployment files, and nothing else:

| File | Owner path | Purpose |
| --- | --- | --- |
| `backend/Dockerfile` | `backend/` | Python 3.12-slim image, non-root, installs the package, runs migrations then uvicorn. |
| `backend/.dockerignore` | `backend/` | Keeps secrets, caches and tests out of the build context. |
| `backend/docker/entrypoint.sh` | `backend/` | `alembic upgrade head` with bounded retries, then `exec "$@"`. |
| `frontend/Dockerfile` | `frontend/` | Node 22 multi-stage build, `next start`, non-root. |
| `frontend/.dockerignore` | `frontend/` | Keeps `node_modules`, `.next` and env files out of the context. |
| `docker-compose.yml` | root | `db` + `backend` + `frontend`, healthchecks, named volume. |
| `.env.example` | root | Stack-level template for the variables the containers need. |
| `deploy/README.md` | root | Portainer instructions, TLS/cookie caveat, operations, troubleshooting. |

No application code changes. No new dependency. No new environment variable name: every `BITREX_*`
key used by compose already exists in `backend/.env.example` and `Settings`, and the compose file
only passes them through.

Two constraints that shaped the design and must be understood by whoever deploys it:

1. **`NEXT_PUBLIC_API_BASE_URL` is a build argument, not runtime configuration.** Next.js inlines
   `NEXT_PUBLIC_*` into the client bundle, so the value must be a URL the *browser* can reach and
   changing it requires rebuilding the frontend image. `frontend/Dockerfile` exposes it as `ARG` and
   compose forwards it as a build arg for exactly this reason.
2. **`BITREX_REFRESH_COOKIE_SECURE=true` requires HTTPS.** `Settings._validate_production` rejects
   `false` in production, and a browser discards a `Secure` cookie sent over plain HTTP, so a
   plain-HTTP deployment would authenticate and then fail to refresh. The stack therefore assumes
   TLS termination in front of it, and `deploy/README.md` documents the throwaway alternative
   (`BITREX_ENV=development`) together with its security cost.

## Why

Without these files the merged code cannot be deployed by anyone who is not running it from a
checkout, which is the stated requirement. They also close the one verification gap in the backend:
27 integration tests require a live PostgreSQL and error out locally.

## Alternatives considered

- **`output: "standalone"` in a new `next.config.ts`.** Smaller runtime image, but it means creating
  a frontend configuration file that does not exist today, for a build-size benefit only. Rejected:
  it is a larger change to Person B's workspace than the task requires. `next start` works as-is.
- **A Kubernetes/Traefik/Caddy stack.** Rejected: `AGENTS.md` §4 forbids undeclared infrastructure.
  TLS is left to whatever the operator already runs.
- **Building images in CI and publishing to a registry.** Rejected for this wave: Portainer builds
  from the Git repository directly, so no registry, credentials, or workflow is needed.
- **Putting compose under `deploy/`.** Rejected: Portainer resolves relative build contexts from the
  compose file's directory, and older versions resolve them from the repository root. A root
  `docker-compose.yml` avoids that ambiguity entirely.

## Impact

- Backend work: three files under `backend/`, no code changes, no migration.
- Frontend work: two files under `frontend/`, no code changes. Person B may want to adopt
  `output: "standalone"` later; the Dockerfile is a single `COPY` away from it.
- Database: no schema change. The entrypoint applies the existing `e7323f524f69` migration.
- Security/audit: images run as non-root (`uid 1001`). No secret is baked into any layer; compose
  requires `POSTGRES_PASSWORD`, `BITREX_JWT_SECRET` and `BITREX_SESSION_IP_HASH_SECRET` to be
  supplied and fails loudly when they are missing. PostgreSQL is not published to the host.
- Who ships first: nobody. This is deployment-only and does not touch the contract.

## Verification status (recorded honestly)

- `docker compose config` — **passes**; the resolved configuration was inspected and every variable
  interpolates as intended.
- The images were **not built** and the stack was **not booted**: the host has no running Docker
  daemon and, separately, the system drive is full, so neither `docker build` nor `npm ci` can run
  here. The first `docker compose up --build` is the real smoke test.

## Open questions

None blocking. Recorded for the maintainer:

- Should `docker-compose.yml` and `.env.example` move to the foundation's ownership explicitly, or
  stay a documented exception? They are at root because Portainer needs them there.
- Should a CI job build both images on push, so a broken Dockerfile is caught before a deploy?
  Not added here: no CI configuration exists in the repository, and adding one is a root-level
  change outside this request.

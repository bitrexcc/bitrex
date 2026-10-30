# Security

Bitrex is a paper-trading simulator, but it still handles credentials, sessions, personal data, and
financial records. Security is designed here before it is implemented; nothing in this document is
currently enforced by code.

---

## 1. Trust boundaries

```text
untrusted ── browser/JS ──▶ HTTP /api ──▶ FastAPI (authority) ──▶ PostgreSQL (system of record)
                                      └─▶ market data provider (untrusted input)
```

| Boundary | Rule |
| --- | --- |
| Browser → API | Every input is untrusted, including hidden fields, prices, balances, roles, ids, and headers |
| API → database | Parameterised queries only; no string-built SQL; no client-supplied sort/table names |
| Provider → API | Market data is external input: validate shape, ranges, timestamps; treat errors/outages as expected |
| Frontend → anywhere else | No direct database access, no admin or service credentials in the bundle, no undocumented endpoints |
| Admin browser → API | Same authentication as users, plus a server-enforced admin role; no separate weaker path |

The backend is the sole authority for authentication, authorization, financial computation, and
state. Anything the client says about money, roles, or entitlements is a hint at most, and is
recomputed or rejected.

---

## 2. Authentication

Proposed model (ADR-0005, **PROPOSED — DECISION REQUIRED**):

- Passwords hashed with **Argon2id** behind an `IAuthProvider` port (parameters recorded with the
  hash; rehash on login when parameters change). Never plaintext, never reversible encryption, never
  logged.
- Password policy: minimum 12 characters, maximum 128, no arbitrary composition rules; reject
  common/breached passwords against a bundled list. (**PROPOSED** — needs sign-off.)
- **Access token:** short-lived JWT (15 min), signed with an asymmetric key or a strong HMAC secret
  from the secret store, `aud`/`iss`/`exp`/`sub`/`jti` validated on every request.
- **Refresh token:** opaque 256-bit random value, stored only as a hash, delivered in an
  `HttpOnly; Secure; SameSite=Lax` cookie scoped to `/api/auth`. Rotated on every refresh; reuse of a
  rotated token revokes the entire session family and writes a security audit event.
- **Client storage:** access token in memory only. No `localStorage`/`sessionStorage`. Refresh cookie
  is not readable by JavaScript and is sent only to `/api/auth`.
- **Logout** revokes the session server-side and clears the cookie. Client-side token discard alone is
  not logout.
- **Blocking** revokes all sessions immediately; the next request fails, refresh fails, and the user
  must sign in again after unblocking.
- Generic failure responses: `401 INVALID_CREDENTIALS` identical for unknown email, wrong password,
  and disabled account within the same timing envelope. Never reveal whether an email exists during
  login. (`registration` necessarily reveals it via `409` and is documented.)
- Timing: password verification runs against a dummy hash when the user does not exist, so response
  time does not disclose account existence.

Session/token decisions still open: cookie-only sessions vs bearer access tokens, refresh rotation
window, absolute session lifetime, cross-origin deployment topology. See ADR-0005 before coding.

---

## 3. Authorization

Evaluation order is fixed (`ARCHITECTURE.md` §7):

```text
authenticate → authorize → account status → entitlement → risk/business rules
```

- **Ownership:** user-facing resources are scoped to the authenticated subject. Another user's object
  returns `404`, not `403`, so existence is not leaked.
- **Roles:** `roles`/`user_roles` are the only source of authorization grants. Roles never come from
  the client, a JWT claim the server did not sign, a header, or a query parameter.
- **Admin:** every `/api/admin/*` route enforces the admin role in a shared dependency, not per-route
  copy-paste. A missing check is a defect, and the API-level tests must include a non-admin request
  for every admin endpoint.
- **Frontend guards are not authorization.** `frontend/app/admin/` route protection is UX only.
- **Entitlements are not authorization.** `IEntitlementService` gates features; it never grants access
  to another user's data, and it is never a substitute for role checks or account-status checks.
- **Account status** (`BLOCKED`) is enforced on every money-moving path and at login. Blocked users
  may keep read access to their own history (**PROPOSED**); they cannot trade, and they cannot obtain
  new sessions.
- **No impersonation**, no "act as user" admin feature, no service accounts with ambient user
  privileges.

---

## 4. Input validation

- Validate at the boundary with explicit schemas: types, ranges, lengths, enums, required/forbidden
  fields. Unknown request fields are rejected (`API.md` §1.1).
- Validate again as domain invariants: quantity > 0, precision/step multiples, min notional, leverage
  range, id formats, state transitions.
- Decimal inputs are parsed from strings into `Decimal` with bounds checks; reject `NaN`, `Infinity`,
  scientific notation, and excessive precision. Never `float(...)` a user-supplied amount.
- Reject control characters and oversized strings; bound every list filter and page size.
- SQL: bound parameters only. Identifiers used in dynamic SQL come from a fixed allowlist.
- Files/uploads are not part of this API; if added later, they need their own review.
- Error responses never echo raw input beyond the offending field name and a safe description.

---

## 5. Rate limiting and abuse resistance

Design before implementing the corresponding endpoints (numbers are **PROPOSED**):

| Surface | Limit sketch | Notes |
| --- | --- | --- |
| `POST /api/auth/login` | per IP + per account, e.g. 5/min, progressive delay, lockout signal after repeated failures | Must not reveal account existence; response timing kept uniform |
| `POST /api/auth/register` | per IP, e.g. 3/hour | Plus disposable-email policy (undecided) |
| `POST /api/auth/refresh` | per session, e.g. 10/min | More than that indicates a client loop |
| `POST /api/orders` | per user, e.g. 10/s burst, 100/min | Risk-relevant; also bounded by open-order limits |
| Admin mutations | per admin, e.g. 20/min | Low volume by nature; log bursts |
| Reads | per user/IP, generous but bounded | Pagination limits are the first defence |

- Responses use `429 RATE_LIMITED` with `Retry-After`; the frontend backs off and does not retry in a
  tight loop.
- The limiter lives in infrastructure (port-backed), not in domain. In-process limiting is acceptable
  for a single instance; a shared store would require a decision and an operational dependency (no
  Redis today).
- Rate limiting is not authorization: it never replaces a permission check.
- Admin-declared reasons and free-text fields are length-bounded to prevent log flooding.

---

## 6. Logging, audit, and redaction

### What is logged

- Authentication events: success, failure, refresh, revocation, reuse detection — with user id (when
  known), IP hash, user agent, and correlation id.
- Authorization failures: `403`/`404` on admin and ownership paths.
- Administrative actions: every mutation with actor, target, action, outcome, reason, before/after
  values, timestamp, correlation id (`admin_actions`).
- Financial state changes: emitted as domain events, not as free-text logs.
- Errors: redacted message, code, request/correlation id, severity.

### What is never logged

Passwords, password hashes, access/refresh tokens, cookies, `Authorization` headers, secrets, full
request bodies for auth endpoints, and database connection strings. Personal data beyond what the
audit purpose requires.

### Redaction rules

- Redact **at write time**, not at read time. A read-time filter leaves the raw store, backups, and
  exports exposed.
- Central redaction helper with a deny-list of key names (`password`, `token`, `authorization`,
  `cookie`, `secret`, `api_key`, `refresh_token`) plus value-pattern matching for bearer tokens.
- Never log entire headers or raw request bodies; log explicit allow-listed fields.
- `error_logs.metadata` and `admin_actions.metadata` are JSON with explicit, minimal keys.
- The admin UI displays redacted data and cannot un-redact it.

### Audit guarantees

`admin_actions` is append-only, includes failed/denied attempts, and is queryable (`GET
/api/admin/actions`). Audit records carry `correlationId` so a UI action, its API request, its events,
and any error log can be joined. Audit rows are never edited or deleted from the panel.

---

## 7. Secrets management

- Secrets come from environment variables or the deployment platform's secret store. No secrets in
  the repository, in `docs/`, in `.env.example`, in tests, in Dockerfiles, or in the frontend bundle.
- `backend/.env.example` and `frontend/.env.example` contain names and placeholder values only.
- Only `NEXT_PUBLIC_*` variables may reach the browser, and they are treated as public.
- Rotate on exposure, and record the rotation (not the value) in the operations log.
- Do not print secrets in debug output, error messages, stack traces, or crash reports.
- Development uses local-only placeholder credentials; there is no shared demo secret.
- Database credentials differ per environment. No production credential is ever used in local
  development.

---

## 8. Sensitive operations

### Blocking a user

- Requires the admin role **and** a reason; audited with actor, target, timestamp, outcome,
  correlation id.
- Revokes sessions and prevents login/trading immediately.
- Does **not** modify ledger history, positions, subscriptions, or plan entitlements. Those are
  separate operations with their own audit requirements — if ever added.
- Self-block and blocking another admin are rejected (`403 FORBIDDEN`, **PROPOSED**) to prevent
  lockout.
- Unblocking does not restore sessions; the user signs in again.
- The UI requires an explicit confirmation that states these effects (`ADMIN.md` §2.2).

### Financial adjustments

There is no endpoint to adjust a balance, edit a ledger entry, or delete a fill. Corrections are
compensating ledger transactions, audited, with a reason. This is a design invariant, not a missing
feature.

### Feature-flag changes

Audited with old/new value and reason; require the admin role and an `Idempotency-Key`. Flags cannot
grant a plan, and plans cannot bypass a flag.

---

## 9. Dependency and vulnerability management

- Dependencies are declared and locked: `uv.lock` (Python, `npm ci`/`package-lock.json` (Node).
- Add a dependency only when it is required, maintained, and justified in review. No transitive
  upgrades as a side effect of unrelated work.
- Run the ecosystem audit tools (`uv`/pip-audit if adopted; `npm audit`) before releases. Pinning a
  known-vulnerable version requires an explicit, documented exception with an expiry date.
- Security fixes are prioritized over feature work and are delivered as a small, isolated change.
- Review transitive additions to the frontend bundle: no analytics, session-replay, or error-reporting
  SDK that can capture tokens or financial data without an accepted decision.
- Keep the runtime current (Python 3.12+, Node 20+ LTS, PostgreSQL 16+); end-of-life runtimes are a
  defect.

---

## 10. Deployment and transport (future)

- TLS everywhere; HSTS in production. No mixed content.
- Cookies: `Secure`, `HttpOnly`, `SameSite=Lax` (or `Strict` where compatible), scoped paths.
- CORS: explicit allowlist of origins; no wildcard with credentials; preflight handled deliberately.
- CSRF: refresh/logout are cookie-authenticated, so require same-site requests and an origin check;
  state-changing endpoints prefer bearer tokens, which are not auto-attached.
- Security headers: CSP without `unsafe-inline` where feasible, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy`, frame-ancestors denial.
- Health/status endpoints must not expose versions with known CVEs, internal hostnames, or credentials.
- Backups of the ledger and event log are encrypted and access-controlled; restoration is tested.

---

## 11. Incident readiness (minimum, before launch)

1. A security contact and private disclosure path (`SECURITY.md` at the repository root is **not yet
   present**; adding it requires a maintainer decision on the contact channel).
2. A documented way to revoke all sessions for a user, and globally.
3. A documented way to disable trading (kill switch) and to pause order placement.
4. A ledger-integrity audit query that compares the balance projection with the entries, plus a
   procedure for the mismatch case.
5. Retention and access policy for `error_logs`, including who may read it.
6. A note in the runbook that paper trading is not real money — but credential compromise is still a
   real incident, because users reuse passwords.

---

## 12. Open security decisions

| Topic | Where |
| --- | --- |
| Access token vs cookie-session model, rotation, lifetimes | ADR-0005 (**DECISION REQUIRED**) |
| Admin provisioning and bootstrapping | ADR-0022 (**DECISION REQUIRED**) |
| Rate-limit numbers and storage | `API.md` §15 item 11, this document §5 |
| Log retention and who may read `error_logs` | `DATABASE.md` §8.2 |
| Whether blocked users retain read access | `API.md` §11, §3 |
| Audit of admin reads | ADR-0022, `API.md` §15 item 13 |

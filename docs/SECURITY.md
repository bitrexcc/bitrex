# Security

**Status: PROPOSED — no security control in this document is implemented.** This is the design and the
set of rules the implementation must satisfy. It exists before the code so that security is a
requirement, not a retrofit.

Read with: [`ARCHITECTURE.md`](ARCHITECTURE.md) · [`API.md`](API.md) §2.3–2.4, §3 ·
[`DATABASE.md`](DATABASE.md) §3, §8 · [`DECISIONS.md`](DECISIONS.md) ADR-017, ADR-022.

---

## 1. Threat model in one page

Bitrex is a paper trading simulator: there is no real money, no custody, and no withdrawal path. That
lowers the *financial* stakes but not the engineering stakes — the realistic threats are:

| Threat | Impact | Primary control |
| --- | --- | --- |
| Account takeover via credential stuffing | Attacker trades as the victim; data exposure | Rate limiting, generic errors, Argon2id, session rotation |
| Privilege escalation to admin | Full visibility of all users; flag control | Server-side role enforcement, audited role grants |
| Unauthorized access to another user's data | Privacy breach, trust loss | `self` scoping on every read, `404` instead of `403` |
| Financial logic abuse (fake balances, client-supplied PnL) | Corrupts the simulation's integrity | Server recomputes everything; client values are inputs to validate |
| Ledger/event tampering | Destroys the audit trail and the product's credibility | Append-only enforcement at the database level |
| Secret leakage via logs, errors, or the repo | Credential compromise | Redaction, no secrets in client, `.env` ignored |
| Abuse of order endpoints (spam, resource exhaustion) | Denial of service for others | Rate limiting, validation, bounded queries |
| XSS/CSRF in the admin panel | Admin session hijack | Output encoding, `HttpOnly`/`SameSite` cookies if cookies are used |

Explicitly **out of scope for now**: real payment processing, KYC/AML, real custody, and regulatory
compliance. They are irrelevant to a virtual-balance simulator, and pretending otherwise would add
controls the product does not need.

---

## 2. Authentication and authorization boundaries

### 2.1 The backend is the sole authority

- Every authenticated request is validated by the backend: signature/expiry for a token, or a
  server-side session lookup.
- The frontend never decides whether an action is permitted. It may *hide* controls for usability; that
  is cosmetic and must never be the only control.
- No endpoint trusts a `userId` from the request body to decide whose data to act on. The acting user is
  derived from the validated credential. A `userId` in a body is either absent or validated to equal the
  authenticated user.

### 2.2 Authentication flow requirements

1. Passwords hashed with **Argon2id** (per-user salt, documented parameters), never MD5/SHA-1/SHA-256
   alone, never plaintext, never reversible encryption.
2. Login failures return one generic `401 INVALID_CREDENTIALS` regardless of cause (unknown email, wrong
   password, blocked account). Distinguishing them builds a user-enumeration oracle.
3. Registration returns `409 EMAIL_ALREADY_REGISTERED`. This does leak existence; accepted for
   usability, and mitigated by rate limiting. **`PROPOSED`** — the alternative (always `202`, send an
   email) requires a mailer, which does not exist.
4. Access tokens are short-lived (proposed 15 min). Refresh tokens are opaque, high-entropy, stored
   **hashed**, single-use, and rotated on every use.
5. **Refresh-token reuse** (a rotated token presented again) is treated as theft: revoke the entire
   token family and force re-authentication.
6. Logout revokes the session server-side. Clearing a cookie client-side is not logout.
7. Failed logins are rate-limited per IP **and** per account.

**`DECISION REQUIRED` (ADR-017):** cookie (`HttpOnly`, `Secure`, `SameSite=Lax/Strict`) vs
`Authorization: Bearer`. The recommendation is access token in memory + refresh token in an `HttpOnly`
cookie, because it avoids `localStorage` token theft. Whatever is chosen, tokens are never stored in
`localStorage` in a form that survives logout.

### 2.3 Authorization levels

| Level | Enforcement point | Failure response |
| --- | --- | --- |
| `public` | none | — |
| `authenticated` | auth dependency validates credential + account status | `401 UNAUTHENTICATED` / `403 ACCOUNT_BLOCKED` |
| `self` | use case verifies resource ownership | `404 NOT_FOUND` — never `403`, which would confirm the resource exists |
| `admin` | role dependency, fails closed | `403 FORBIDDEN` |
| entitlement | `IEntitlementService.check()` in the use case | `403 ENTITLEMENT_REQUIRED` |

### 2.4 Independence of the three gates

A request passes only if **all** applicable gates pass, evaluated independently:

```text
1. Authentication      → who is this?
2. Account status      → is the account allowed to act?  (blocked ⇒ deny, always)
3. Authorization       → does this user own this resource / hold this role?
4. Entitlement         → does the plan include this feature?
5. Feature flag        → is the capability switched on?
6. Risk / business     → does the account have margin, is the market open?
```

A paid plan never overrides a block. A flag never grants an entitlement. An entitlement never grants
authorization. Conflating any two of these is a security bug, not a convenience.

---

## 3. Admin authorization

1. **Every** `/api/admin/*` route declares an admin dependency. There is no "internal" admin route that
   skips it, and no route that checks the role inside the handler body instead of a dependency (a
   forgotten `if` is a silent bypass; a missing dependency is visible in the route signature).
2. The dependency fails **closed**: an unresolvable role, a missing claim, or a store error results in
   `403`, never in `allow`.
3. Admin role is read from the database (`user_roles`), not from a client-supplied claim that could be
   forged if signing keys leak. A token claim may be used as a fast path only if it is re-verified
   against the database for sensitive actions.
4. Admin UI route hiding is cosmetic. A direct API call with a user token returns `403`.
5. Admin sessions are subject to the same expiry as user sessions. There is no "remember me forever"
   for admins.
6. **Role provisioning** is `DECISION REQUIRED` (ADR-022). `POST /api/admin/users/{userId}/roles` is
   documented but **must not be implemented** until decided — a self-service privilege-escalation path
   is the worst possible default.
7. Tests must assert `403` for a non-admin token and `401` for no token on **every** admin route. A
   parameterized test over the route table, so a new route cannot be added without coverage.

---

## 4. Input validation

Validate at the boundary, then trust the validated value internally.

| Input | Rules |
| --- | --- |
| JSON bodies | Schema-validated (Pydantic). Unknown fields rejected (`extra="forbid"`) — silent ignoring hides client bugs and can mask an attack. |
| Decimal strings | Regex `^-?\d+(\.\d+)?$`; parsed to `Decimal`; range-checked; precision-checked against the instrument |
| Enums | Closed sets; unknown value ⇒ `400 VALIDATION_ERROR` |
| IDs | Must parse as UUID; malformed ⇒ `400`, not `500` |
| Timestamps | ISO 8601 with offset; naive datetimes rejected |
| Strings | Max length enforced; trimmed; control characters rejected |
| Query params | Only documented parameters accepted (`400 UNKNOWN_QUERY_PARAMETER`) |
| Page size | Clamped to a maximum (100 lists / 200 events) — never unbounded |
| Sort fields | Allowlist only; never interpolated into SQL |
| File uploads | None exist. If added, validate type by content, not extension, and cap size |

Additional rules:

- **No string interpolation into SQL.** Parameterized queries only, including `ORDER BY` (allowlist) and
  `LIMIT` (bound parameter).
- **No shell execution** from request data. None is planned.
- **No `eval`/`exec`/`pickle`** on external input.
- **No reflection of unescaped input** into HTML — React escapes by default; `dangerouslySetInnerHTML` is
  forbidden for any user- or admin-supplied content.
- Validation happens **before** business logic, and business logic re-validates domain invariants. Both
  layers, because the transport layer cannot know instrument precision and the domain layer cannot know
  what the client sent.
- Error responses list *which field* failed and *why*, never the internal representation or a stack trace.

---

## 5. Rate limiting

**`PROPOSED — DECISION REQUIRED`** on exact thresholds. The requirement is not optional.

| Endpoint group | Proposed limit | Rationale |
| --- | --- | --- |
| `POST /api/auth/login` | 5 / 5 min per IP+account, then backoff | Credential stuffing |
| `POST /api/auth/register` | 3 / hour per IP | Account farming |
| `POST /api/auth/refresh` | 30 / hour per session | Rotation abuse |
| `POST /api/orders` | 10 / sec per user, 100 / min | Order spam, engine load |
| `POST /api/positions/{id}/close` | 10 / min per user | Same |
| `GET /api/market/prices` | 10 / sec per IP | Polling load |
| `/api/admin/*` | 60 / min per admin | Accidental loops |

Rules:

- Limits are enforced **server-side**, in a shared store, not in the frontend. A client-side throttle is
  a UX nicety, not a control.
- `429` includes `Retry-After` and the `X-RateLimit-*` headers documented in `API.md` §2.12.
- Rate-limit state must not itself become a DoS vector (no unbounded key growth; keys expire).
- **No Redis** at this stage: a single-process in-memory limiter is acceptable for a two-user
  development setup, but it must be documented as not surviving multiple workers. A distributed store is
  a decision, not a silent addition (`AGENTS.md` §1.9).
- Login limiting must count **failures**, not successes, so a legitimate user is not locked out by
  normal use — and must not reveal whether the account exists.

---

## 6. Audit logging

Audited events (see `DATABASE.md` §8.1):

| Action | Recorded fields |
| --- | --- |
| User blocked / unblocked | actor, target, reason, before/after status, timestamp, outcome, correlation ID |
| Feature flag changed | actor, key, old value, new value, reason, timestamp, outcome |
| Role granted / revoked | actor, target, role, reason, timestamp, outcome |
| Ledger correction | actor, entry reference, amount, reason, timestamp, outcome |
| Login failure (threshold) | account identifier (not password), IP, timestamp, outcome |
| Admin read of another user's data | actor, target, endpoint, timestamp |

Requirements:

- Audit records are **append-only** (`DATABASE.md` §7.4) and cannot be edited or deleted through the
  application.
- A failed admin action is audited too. "It didn't work" is exactly what an investigation needs.
- Audit records are written **in the same transaction** as the action they describe, so an action cannot
  succeed without its audit row.
- **Never** log: passwords, password hashes, access/refresh tokens, cookies, `Authorization` headers,
  secret env values, full request bodies containing credentials.
- Audit records must be readable by an operator without a database console (via `GET /api/admin/actions`).

---

## 7. Sensitive data redaction

### 7.1 What is sensitive

| Data | Handling |
| --- | --- |
| Passwords | Never logged, never returned, never stored reversibly. Hashed with Argon2id. |
| Password hashes | Never returned by any API, including admin endpoints. |
| Access / refresh tokens | Never logged. Refresh tokens stored hashed. Never in URLs. |
| Session cookies | Never logged. `HttpOnly`, `Secure` in production. |
| `Authorization` header | Redacted to `Bearer <redacted>` in any log or error context. |
| Database URL / connection strings | Never logged; redacted to `postgresql://<redacted>@host/db`. |
| Secret env values | Never logged, never echoed at startup (log the variable *name* only, and whether it is set). |
| User email | Personal data. Admin-only, redacted in logs, never exposed to other users. |
| IP addresses | Security-relevant; retained for a bounded window, not displayed to users. |

### 7.2 Redaction mechanics

- A single redaction utility is used everywhere (logging filter + error serialization). Ad-hoc
  `if "password" in text` checks are not acceptable — they miss `passwd`, `secret`, `token`, `api_key`,
  nested structures, and header casing.
- Redaction is applied at the **sink** (log handler, error serializer), not only at the call site, so a
  forgotten call site cannot leak.
- `error_log.context` is redacted before insert (`DATABASE.md` §8.2). Stack traces are stored
  server-side only and never returned by the API.
- Client-facing error messages are generic for 5xx: "An unexpected error occurred" plus the
  `correlationId`. No SQL, no file paths, no library versions.

### 7.3 Frontend

- The frontend holds no secrets. `NEXT_PUBLIC_*` variables are public by definition.
- Tokens are not written to `localStorage` in a form that survives logout, and never logged to the
  console in production builds.
- Error boundaries show a generic message plus the `correlationId`, never a raw API error object.

---

## 8. Session and token strategy

`DECISION REQUIRED` (ADR-017). The requirements that hold regardless of the choice:

1. Access credentials expire quickly (proposed 15 min).
2. Refresh is single-use and rotated; reuse revokes the family.
3. Logout revokes server-side.
4. Tokens are bound to a session record so they can be revoked individually and listed for the user
   (multi-device).
5. Signing keys (if JWT) are rotated with an overlap window; `kid` is present in the header.
6. No token in a URL query string (they leak via referrers and logs).
7. Cookies, if used, are `HttpOnly`, `Secure` in production, and `SameSite=Lax` at minimum; state-changing
   requests are CSRF-protected (double-submit token or `SameSite=Strict` for the admin panel).
8. Clock skew tolerance is bounded (≤ 60 s) and documented.

---

## 9. Dependency and vulnerability management

- **Minimal dependencies.** Every added dependency is a liability. `AGENTS.md` §1.9: no infrastructure
  packages without a recorded decision.
- **Pinned and locked.** `uv.lock` for Python, `package-lock.json` for Node. Both committed. No floating
  `latest` in production dependencies.
- **Auditing.** Run the ecosystem's audit tooling as part of dependency review:
  - Python: `uv pip list` review + a vulnerability scan (e.g. `pip-audit`) before adding or upgrading.
  - Node: `npm audit` on install; do not add a dependency with a known high-severity advisory.
- **Upgrade cadence.** Security patches are applied promptly; feature upgrades are batched and reviewed.
  An agent must not perform a broad dependency upgrade as part of an unrelated task.
- **No post-install scripts from untrusted packages.** Review any package that runs code on install.
- **Lockfile changes are reviewed**, not rubber-stamped — a lockfile diff is where a supply-chain
  change hides.

---

## 10. Safe handling of user-blocking actions

Blocking is the most consequential admin action in this product, so it gets explicit rules.

1. **Reversible and non-destructive.** Blocking sets `users.status = 'blocked'` with actor, reason, and
   timestamp. It does not delete data, does not close positions, and does not alter the ledger.
2. **Backend-enforced effect.** A blocked user is denied at the `authenticated` gate
   (`403 ACCOUNT_BLOCKED`), except `GET /api/auth/me`, which reports the blocked status so the UI can
   explain it.
3. **Reason is mandatory** (5–500 chars) and is recorded in `admin_actions` and on the user row.
4. **Fully audited.** Actor, target, action, reason, before/after status, timestamp, outcome, correlation
   ID. Written in the same transaction as the status change.
5. **Idempotent.** Blocking an already-blocked user returns the current state rather than an error;
   `Idempotency-Key` prevents a double-submit from producing two audit entries.
6. **No silent side effects.** Whether blocking cancels the user's open orders is **`DECISION
   REQUIRED`**. Until decided, the API and UI must not promise either behavior, and the implementation
   must not cancel orders — an undocumented side effect on financial state is worse than the
   inconvenience of leaving them resting.
7. **No privilege side effects.** Blocking does not revoke roles, change the plan, or touch the ledger.
8. **Unblocking is symmetric** and equally audited.
9. **Self-protection.** An admin cannot block themselves; the use case must reject it. Otherwise a
   single mistaken click can lock out the only administrator.
10. **Last-admin protection.** If blocking would remove the final active admin, the action is rejected
    with a clear error. **`PROPOSED`** — requires the role model from ADR-022.

---

## 11. Financial-integrity controls (security-adjacent)

These are correctness rules with a security dimension, because a simulator whose numbers can be
influenced by the client is not trustworthy.

1. **Never trust client-supplied** balances, equity, PnL, margin, leverage validity, fee amounts, or
   order fill prices. All are recomputed server-side.
2. **Never accept a client-provided mark price** for PnL, margin, or liquidation.
3. **Ledger immutability** enforced in the database, not only in code (`DATABASE.md` §7.4).
4. **No direct balance updates** anywhere. Balances are derived (`ARCHITECTURE.md` §6).
5. **Idempotency at the database level** so a retry cannot double-post or double-order.
6. **Reconciliation** — a job (and a test) that asserts `cached_balance` equals the ledger fold, and
   `WALLET = AVAILABLE + RESERVED_MARGIN` per user. A discrepancy is an incident, not a warning.

---

## 12. Implementation status

| Control | Status |
| --- | --- |
| Authentication (any form) | **Not implemented** |
| Authorization / admin role check | **Not implemented** (no routes exist) |
| Password hashing | **Not implemented** |
| Session / token handling | **Not implemented** |
| Rate limiting | **Not implemented** |
| Audit logging | **Not implemented** (schema documented only) |
| Redaction utility | **Not implemented** |
| Ledger immutability enforcement | **Not implemented** (design documented only) |
| Dependency lockfiles | Backend: generated by `uv sync`. Frontend: not yet generated |

Nothing in this document has been verified against a running system, because there is no running system.

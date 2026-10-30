# Change requests (backend)

A change request is how **Person A** asks for a shared change (API contract, shared convention,
root documentation) without editing files outside `backend/`. The same mechanism exists for the
frontend in `frontend/change-requests/`.

## When to write one

- `docs/API.md` needs a new/renamed/removed endpoint, field, query parameter, status code, or error
  code.
- A semantic rule is missing or ambiguous (cancellation, idempotency, entitlement gating, decimal
  formatting).
- A shared convention must change (env var names, timestamps, pagination, auth header behaviour).

Do **not** implement against an unagreed change, and do not edit `docs/` yourself.

## File naming

`change-requests/YYYY-MM-DD-<slug>.md` — for example `2026-11-02-order-cancel-semantics.md`.
One topic per file.

## Template

```markdown
# Change request: <short title>

- Requester: Person A (backend)
- Date: 2026-11-02
- Affected contract: docs/API.md §12 "DELETE /api/orders/{orderId}"
- Decision needed by: 2026-11-05

## Current documented behaviour
Quote the exact contract text or state that it is undefined.

## Proposed change
Exact fields/methods/paths/codes, with types and semantics. For removed or renamed items, state the
compatibility impact.

## Why
What cannot be implemented correctly without this.

## Alternatives considered
Including "keep the current contract and change the implementation instead".

## Impact
- Backend work:
- Frontend work:
- Database: (migration needed? yes/no)
- Security/audit:
- Who ships first:

## Open questions
Anything the maintainer must decide rather than assume.
```

## Outcome

The maintainer either updates `docs/API.md` (and `docs/DECISIONS.md` when a policy is chosen) or
declines with a reason recorded on the request. Both sides then implement against the updated
contract in the same wave. A change request is not permission to code ahead.

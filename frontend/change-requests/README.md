# Change requests (frontend)

A change request is how **Person B** asks for a shared change (API contract, shared convention, root
documentation) without editing files outside `frontend/`. The backend equivalent is
`backend/change-requests/`; both follow the same template.

## When to write one

- `docs/API.md` lacks a field/endpoint/filter your screen needs, or documents one ambiguously.
- A response shape cannot support a required UI state (e.g. no staleness flag, no total, no
  pagination metadata).
- An error code is missing for a case you must display.
- A shared convention must change (auth transport, decimal formatting, timestamps, idempotency).

Do **not** code against an assumption and do not edit `docs/` yourself.

## File naming and template

`change-requests/YYYY-MM-DD-<slug>.md`, one topic per file. Use the template in
[`../../backend/change-requests/README.md`](../../backend/change-requests/README.md), with:

- **Requester:** Person B (frontend)
- **Screen(s):** the admin or dashboard screen that needs it (link `docs/ADMIN.md` section)
- **Affected contract:** exact `docs/API.md` section
- **Impact:** which client modules change, whether backend work is required, who ships first

## Outcome

The maintainer updates `docs/API.md` (and `docs/DECISIONS.md` for policy) or declines with a recorded
reason. Implementation follows the updated contract; no speculative client code is merged in the
meantime.

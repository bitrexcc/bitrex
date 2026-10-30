"""Bitrex backend package.

Layer layout (dependencies point inwards only — see ``docs/ARCHITECTURE.md`` §2):

- :mod:`bitrex.domain` — entities, value objects, events, policies, pure services. No I/O, no frameworks.
- :mod:`bitrex.application` — use cases, ports, DTOs, transaction boundaries.
- :mod:`bitrex.infrastructure` — adapters implementing the ports (database, market data, auth, events).
- :mod:`bitrex.presentation` — FastAPI app, routes, schemas, error mapping, DI composition root.

This package is scaffolding: the layers are empty by design.
"""

__all__: list[str] = []

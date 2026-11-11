"""Deterministic test doubles for every declared port.

``docs/ARCHITECTURE.md`` section 4.1 requires two implementations per port: a real one in
``infrastructure/`` and a deterministic double here, sharing a contract test where practical.
These doubles are test-only. They are never imported by production code.
"""

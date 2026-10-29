"""Bitrex backend package.

Bitrex is a crypto futures **paper trading simulator**. This package is a scaffold: it defines the
layer structure and nothing else. No application logic is implemented.

Layers (dependencies point inward):

    presentation -> application -> domain
    infrastructure implements abstractions declared by application/domain

See AGENTS.md and ../docs/ARCHITECTURE.md for the binding rules.
"""

__version__ = "0.0.0"

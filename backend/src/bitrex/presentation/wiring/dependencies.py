"""FastAPI dependencies that expose the composition root to thin routers."""

from __future__ import annotations

from fastapi import Request

from bitrex.presentation.wiring.container import Container


def get_container(request: Request) -> Container:
    container = request.app.state.container
    if not isinstance(container, Container):
        raise RuntimeError("Application container is not configured.")
    return container

"""The three ``backend.hooks`` entries: ``routes``, ``on_startup``, ``on_shutdown``.

The gateway executes this file once per hook entry, so it holds no state of its
own; the route records live in :mod:`routes`. SI Radar Companion has no background
work to start or stop -- its registry is file-backed and Issue Radar is reached
in-process on demand -- so startup and shutdown are no-ops that keep the
manifest's three hook entries honest.
"""

from __future__ import annotations

import logging
from typing import Any

from . import _host, routes

logger = logging.getLogger("kirocrew.app.si-crewapp-radar-companion")


def register_routes(ctx: Any) -> list[_host.Route]:
    """``hooks.routes``: bind *ctx* and return this app's route records."""
    return routes.register_routes(ctx)


async def on_startup(ctx: Any) -> None:
    """No runtime to start: the registry is file-backed and Issue Radar is reached on demand."""
    logger.debug("radar-companion: started (no background work)")


async def on_shutdown(ctx: Any) -> None:
    """No runtime to stop."""
    logger.debug("radar-companion: stopped")

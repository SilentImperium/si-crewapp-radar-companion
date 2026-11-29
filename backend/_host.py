"""The Kiro Crew gateway seam for SI Radar Companion, in one module.

An external app's Python runs inside the gateway process. This app needs exactly
two host surfaces:

1. The App Kit context handed to its hooks (``ctx``): the data directory
   (``ctx.data_dir``), which holds the companion's own registry.
2. The route records the gateway's ``RouteRegistry`` accepts (App Kit level 1):
   a frozen :class:`Route` with a ``method``, a ``path`` (relative to
   ``/api/apps/si-crewapp-radar-companion``) and a ``handler`` callable as
   ``handler(request, ctx)`` (current gateways pass the app context; older
   ones call ``handler(request)`` - handlers accept the context optionally).

Everything else the app does -- reaching Issue Radar's store layer in-process --
lives in :mod:`radar`. Nothing in this module imports ``kiro_crew``.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("kirocrew.app.si-crewapp-radar-companion")

APP_NAME = "si-crewapp-radar-companion"


@dataclass(frozen=True)
class Route:
    """One route record for the gateway's ``RouteRegistry``.

    ``path`` is relative to ``/api/apps/si-crewapp-radar-companion``; ``handler``
    is called as ``handler(request, ctx)`` (or ``handler(request)`` on older
    gateways) and returns a web response.
    """

    method: str
    path: str
    handler: Callable[..., Any]


_bound_lock = threading.Lock()
_bound_ctx: Any | None = None


def bind(ctx: Any) -> None:
    """Make *ctx* the context every host read below consults."""
    global _bound_ctx
    with _bound_lock:
        _bound_ctx = ctx


def bound() -> Any | None:
    """The context :func:`bind` installed, or ``None`` before ``register_routes``."""
    with _bound_lock:
        return _bound_ctx


def app_data_dir() -> Path:
    """The app's data directory (``ctx.data_dir``), created on first use."""
    ctx = bound()
    data_dir = getattr(ctx, "data_dir", None)
    if data_dir is None:
        raise RuntimeError(
            "radar-companion has no data directory yet (register_routes has not run)"
        )
    path = Path(data_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path

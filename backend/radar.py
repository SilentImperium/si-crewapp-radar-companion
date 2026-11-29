"""Reach Issue Radar's store layer in-process, degrading gracefully when it is off.

In-process apps are namespaced in ``sys.modules`` as
``_kirocrew_app_<app_name>.<dotted path>``. When Issue Radar is enabled, its
modules (``provider``, ``store``, ``crew_store``) are resident and this module
calls their store layer directly -- the same calls Issue Radar's own routes make,
so there is no HTTP hop and no cross-app auth gate. When Issue Radar is disabled
its modules are absent, so every function here answers "unavailable" and the
companion degrades to scan + registry-only.
"""

from __future__ import annotations

import sys
from typing import Any

_PREFIX = "_kirocrew_app_issue-radar."


def _module(dotted: str) -> Any | None:
    return sys.modules.get(f"{_PREFIX}{dotted}")


def available() -> bool:
    """True when Issue Radar's provider, store and crew_store modules are resident."""
    return (
        _module("provider") is not None
        and _module("store") is not None
        and _module("crew_store") is not None
    )


def _root(store: Any, owner: str, repo: str, provider: str, host: str) -> Any:
    """The provider subtree that scopes this repo's data (GitHub -> the base dir)."""
    return store.provider_root(owner, repo, provider=provider, host=host)


def is_repo_connected(
    owner: str, repo: str, provider: str = "github", host: str = "github.com"
) -> bool:
    """Whether the repo is a connected repo in Issue Radar. False when it is off."""
    store = _module("store")
    if store is None:
        return False
    try:
        return bool(store.is_repo_connected(owner, repo, provider=provider, host=host))
    except Exception:  # noqa: BLE001 - a store read must never break a scan
        return False


def connect_repo(
    owner: str, repo: str, provider: str = "github", host: str = "github.com"
) -> None:
    """Register the repo as a connected repo in Issue Radar (idempotent).

    Raises :class:`RuntimeError` when Issue Radar is not available.
    """
    store = _module("store")
    if store is None:
        raise RuntimeError("Issue Radar is not available")
    root = _root(store, owner, repo, provider, host)
    store.add_connected_repo(owner, repo, provider=provider, host=host, root=root)


def existing_crews(
    owner: str, repo: str, provider: str = "github", host: str = "github.com"
) -> list[dict[str, Any]]:
    """The non-retired crews Issue Radar holds for this repo (empty when off)."""
    store = _module("store")
    crew_store = _module("crew_store")
    if store is None or crew_store is None:
        return []
    try:
        root = _root(store, owner, repo, provider, host)
        return list(crew_store.list_crews(owner, repo, root))
    except Exception:  # noqa: BLE001
        return []


def create_crew(
    owner: str,
    repo: str,
    name: str,
    provider: str = "github",
    host: str = "github.com",
) -> dict[str, Any]:
    """Create a crew named *name*. Raises Issue Radar's ``CrewStoreError`` on a name clash."""
    store = _module("store")
    crew_store = _module("crew_store")
    if store is None or crew_store is None:
        raise RuntimeError("Issue Radar is not available")
    root = _root(store, owner, repo, provider, host)
    return crew_store.create_crew(owner, repo, {"name": name}, root)


def suggest_names(
    owner: str, repo: str, provider: str = "github", host: str = "github.com"
) -> list[str]:
    """Unused crew names Issue Radar would suggest (empty when it is off)."""
    store = _module("store")
    crew_store = _module("crew_store")
    if store is None or crew_store is None:
        return []
    try:
        root = _root(store, owner, repo, provider, host)
        return list(crew_store.suggest_names(owner, repo, root))
    except Exception:  # noqa: BLE001
        return []

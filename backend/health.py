"""Per-folder health for SI Radar Companion.

Given a scanned folder item (from :mod:`scanner`, enriched with the registry and
Issue Radar state by :mod:`routes`) and whether Issue Radar is available, compute
a single primary health, the issues behind it, and the in-app actions that can
remediate it.

Git setup (``git init`` / adding a remote) is surfaced as a *read-only* health,
never an in-app action, so the companion never mutates a local repo. The only
actions the companion performs are the safe ones it already knows how to do:
register the repo, and create a crew.
"""

from __future__ import annotations

from typing import Any

#: Primary health states, best-first. The UI maps each to a chip tone.
HEALTHS = (
    "healthy",
    "needs-register",
    "needs-crew",
    "needs-remote",
    "needs-git",
    "stale",
)


def assess(item: dict[str, Any], radar_ok: bool) -> dict[str, Any]:
    """Assess one scanned folder.

    *item* carries ``git{is_repo, has_origin}``, the parsed identity (when any),
    ``registered``, ``connected`` and ``crew_id``. Returns ``{health, is_repo,
    has_origin, registered, connected, crew_id, issues[], actions[]}`` where each
    action is ``{id, label}``.
    """
    git = item.get("git") or {}
    is_repo = bool(git.get("is_repo"))
    has_origin = bool(git.get("has_origin"))
    registered = bool(item.get("registered"))
    crew_id = item.get("crew_id")
    connected = bool(item.get("connected"))

    issues: list[str] = []
    actions: list[dict[str, str]] = []

    if not is_repo:
        health = "needs-git"
        issues.append("not a git repository (run git init)")
    elif not has_origin:
        health = "needs-remote"
        issues.append("git repo has no origin remote")
    elif not registered:
        health = "needs-register"
        issues.append("not in the companion registry")
        actions.append({"id": "register", "label": "Register"})
    elif radar_ok and not crew_id:
        health = "needs-crew"
        issues.append("registered, but no crew in Issue Radar")
        actions.append({"id": "create-crew", "label": "Create crew"})
    else:
        health = "healthy"

    return {
        "health": health,
        "is_repo": is_repo,
        "has_origin": has_origin,
        "registered": registered,
        "connected": connected,
        "crew_id": crew_id,
        "issues": issues,
        "actions": actions,
    }

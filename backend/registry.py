"""The companion's own registry of on-boarded repositories (add-only).

Lives at ``<app data dir>/registry.json``. Each entry is one local clone the user
pointed the companion at, with its parsed identity (provider, host, owner, repo),
the git remote it came from, the folder it was scanned from, and its status.

Scanning is add-only: a folder the user removes is marked ``stale`` and its crew
is left untouched; nothing is ever deleted.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from ._host import app_data_dir

_lock = threading.Lock()

SCHEMA = "si-crewapp-radar-companion/registry@2"

#: The identity that names a repository across re-scans: provider|host|owner|repo.
_IDENTITY_KEYS = ("provider", "host", "owner", "repo")

#: The volatile + snapshot fields a health upsert refreshes. Add-only: a scan never
#: downgrades ``status`` (a ``registered`` entry stays registered).
_SNAPSHOT_KEYS = (
    "folder", "name", "url", "owner", "repo", "provider", "host",
    "git", "health", "last_seen", "connected", "crew_id",
)


def _identity(entry: dict[str, Any]) -> str:
    """Name an entry across re-scans.

    A folder with a git identity is named ``provider|host|owner|repo``; a folder
    with no git identity (plain folder / no origin) is named ``folder:<path>`` so
    it can still be tracked in the health ledger until it gains an identity.
    """
    keys = [str(entry.get(k) or "") for k in _IDENTITY_KEYS]
    if any(keys):
        return "|".join(keys)
    return f"folder:{entry.get('folder') or ''}"


def identity_for(entry: dict[str, Any]) -> str:
    """Public: the identity string that names *entry* (see :func:`_identity`)."""
    return _identity(entry)


def path() -> Path:
    return app_data_dir() / "registry.json"


def load() -> list[dict[str, Any]]:
    """Every registered entry, oldest first. A missing or corrupt file is []."""
    p = path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entries = data.get("entries") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        return []
    return [e for e in entries if isinstance(e, dict)]


def find(identity: str) -> dict[str, Any] | None:
    """The registered entry with this identity, or ``None``."""
    for entry in load():
        if _identity(entry) == identity:
            return entry
    return None


def upsert(entry: dict[str, Any]) -> dict[str, Any]:
    """Add *entry* if its identity is new; otherwise keep it and refresh volatile fields.

    Add-only: a known identity is never removed -- only its ``folder`` and
    ``status`` are kept current. Returns the entry as stored.
    """
    identity = _identity(entry)
    with _lock:
        entries = load()
        stored: dict[str, Any] | None = None
        for i, existing in enumerate(entries):
            if _identity(existing) == identity:
                stored = existing
                stored["folder"] = entry.get("folder") or stored.get("folder")
                if entry.get("status"):
                    stored["status"] = entry["status"]
                entries[i] = stored
                break
        if stored is None:
            stored = dict(entry)
            entries.append(stored)
        _write({"schema": SCHEMA, "entries": entries})
    return stored


def bulk_upsert_health(snapshots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Record a health snapshot for many entries in a single write (add-only).

    Each *snapshot* refreshes the volatile/snapshot fields of a known entry, or
    adds it as ``seen`` when new. A ``registered`` entry keeps its status; a
    ``stale`` entry whose folder has reappeared is revived to ``seen``. Returns
    the full entry list as stored.
    """
    with _lock:
        entries = load()
        index = {_identity(e): i for i, e in enumerate(entries)}
        for snap in snapshots:
            identity = _identity(snap)
            i = index.get(identity)
            if i is None:
                entries.append({"status": "seen"})
                i = len(entries) - 1
                index[identity] = i
            stored = entries[i]
            if stored.get("status") == "stale":
                stored["status"] = "seen"  # the folder is back
            for k in _SNAPSHOT_KEYS:
                v = snap.get(k)
                if v is not None:
                    stored[k] = v
            stored.setdefault("status", "seen")
        _write({"schema": SCHEMA, "entries": entries})
    return entries


def mark_stale(identities: list[str]) -> int:
    """Mark the given identities ``stale`` (their folder vanished). Returns the count."""
    wanted = set(identities)
    with _lock:
        entries = load()
        n = 0
        for entry in entries:
            if _identity(entry) in wanted and entry.get("status") != "stale":
                entry["status"] = "stale"
                n += 1
        if n:
            _write({"schema": SCHEMA, "entries": entries})
    return n


def _write(data: dict[str, Any]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(p)

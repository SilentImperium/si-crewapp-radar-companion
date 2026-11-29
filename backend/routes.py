"""HTTP routes for SI Radar Companion, served in-process by the gateway.

Mounted at ``/api/apps/si-crewapp-radar-companion/``. Each handler takes an aiohttp
``request`` plus the app ``ctx`` (current gateways pass it; older ones don't - the
default keeps both working) and returns a ``web.json_response``. The routes:

    POST /scan          {folder}         -> {folder, radar_available, repos[], count}
    POST /register      {owner, repo...} -> {ok, crew_id, radar_available, errors[]}
    POST /register-all  {folder}         -> {radar_available, registered, results[]}
    POST /pick-folder   (no body)        -> {folder} (null when the user cancelled)
    GET  /registry      (no body)        -> {radar_available, entries[]}

A single repo can be registered into the companion's own registry (always) and,
when Issue Radar is running, as a connected repo plus a crew (see :mod:`radar`).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from aiohttp import web

from . import _host, health, picker, radar, registry, scanner

logger = logging.getLogger("kirocrew.app.si-crewapp-radar-companion")


async def _body(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001 - a non-JSON body is just "no fields"
        return {}
    return data if isinstance(data, dict) else {}


def _register_one(entry: dict[str, Any]) -> dict[str, Any]:
    """Register one repo into the companion registry and (when available) Issue Radar.

    Returns a result record: the registry entry, the crew id when a crew was
    created, and a list of human-readable errors when Issue Radar was off.
    """
    owner = str(entry.get("owner") or "")
    repo = str(entry.get("repo") or "")
    provider = str(entry.get("provider") or "github")
    host = str(entry.get("host") or "github.com")
    name = str(entry.get("name") or repo)
    url = str(entry.get("url") or "")
    folder = str(entry.get("folder") or "")
    errors: list[str] = []
    crew_id: str | None = None

    # 1) the companion's own registry (always available)
    reg_entry = registry.upsert(
        {
            "owner": owner,
            "repo": repo,
            "provider": provider,
            "host": host,
            "url": url,
            "folder": folder,
            "name": name,
            "status": "registered",
        }
    )

    # 2) Issue Radar: a connected repo, then a crew (reusing one if it exists)
    if radar.available():
        try:
            radar.connect_repo(owner, repo, provider, host)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"connect repo failed: {exc}")
        try:
            crews = radar.existing_crews(owner, repo, provider, host)
            if crews:
                crew_id = str(crews[0].get("id") or "")
            else:
                for candidate in [name, *radar.suggest_names(owner, repo, provider, host)]:
                    if not candidate:
                        continue
                    try:
                        record = radar.create_crew(owner, repo, candidate, provider, host)
                        crew_id = str(record.get("id") or "")
                        break
                    except Exception:  # noqa: BLE001 - name clash: try the next candidate
                        continue
                if crew_id is None:
                    errors.append("no crew name available for this repo")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"crew creation failed: {exc}")
    else:
        errors.append("Issue Radar is not available; registered in the companion registry only")

    return {
        "ok": crew_id is not None,
        "owner": owner,
        "repo": repo,
        "provider": provider,
        "host": host,
        "crew_id": crew_id,
        "registry": reg_entry,
        "errors": errors,
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _scan(request: web.Request, ctx: Any = None) -> web.Response:
    body = await _body(request)
    folder = str(body.get("folder") or "").strip()
    if not folder:
        return web.json_response({"error": "folder is required"}, status=400)
    found = scanner.scan_folder(folder)
    radar_ok = radar.available()

    repos: list[dict[str, Any]] = []
    present: list[str] = []
    snapshots: list[dict[str, Any]] = []
    for item in found:
        identity = registry.identity_for(item)
        registered = registry.find(identity) is not None
        if radar_ok and item.get("owner") and item.get("repo"):
            connected = radar.is_repo_connected(
                item["owner"], item["repo"], item["provider"], item["host"]
            )
            crews = radar.existing_crews(
                item["owner"], item["repo"], item["provider"], item["host"]
            )
        else:
            connected, crews = False, []
        enriched: dict[str, Any] = {
            **item,
            "registered": registered,
            "connected": connected,
            "crew_count": len(crews),
            "crew_id": str(crews[0].get("id") or "") if crews else None,
        }
        health_info = health.assess(enriched, radar_ok)
        # persist the health snapshot so the registry doubles as a health ledger
        snapshots.append(
            {
                "folder": item.get("folder"),
                "name": item.get("name"),
                "owner": item.get("owner"),
                "repo": item.get("repo"),
                "provider": item.get("provider"),
                "host": item.get("host"),
                "url": item.get("url"),
                "git": item.get("git"),
                "health": health_info["health"],
                "last_seen": _now_iso(),
                "connected": connected,
                "crew_id": enriched["crew_id"],
            }
        )
        repos.append({**enriched, **health_info, "identity": identity})
        present.append(identity)

    # the companion tracks health: refresh every scanned folder in one write
    registry.bulk_upsert_health(snapshots)

    # mark any previously-tracked entry whose folder is no longer present as stale
    gone = [
        registry.identity_for(e)
        for e in registry.load()
        if registry.identity_for(e) not in set(present)
    ]
    if gone:
        registry.mark_stale(gone)

    return web.json_response(
        {"folder": folder, "radar_available": radar_ok, "repos": repos, "count": len(repos)}
    )


async def _register(request: web.Request, ctx: Any = None) -> web.Response:
    body = await _body(request)
    if not str(body.get("owner") or "") or not str(body.get("repo") or ""):
        return web.json_response({"error": "owner and repo are required"}, status=400)
    result = _register_one(body)
    if not radar.available():
        result["radar_available"] = False
    return web.json_response(result)


async def _register_all(request: web.Request, ctx: Any = None) -> web.Response:
    body = await _body(request)
    folder = str(body.get("folder") or "").strip()
    if not folder:
        return web.json_response({"error": "folder is required"}, status=400)
    radar_ok = radar.available()
    found = scanner.scan_folder(folder)
    results: list[dict[str, Any]] = []
    registered = 0
    for item in found:
        # only folders with a git identity can be registered / on-boarded
        if not item.get("owner") or not item.get("repo"):
            results.append(
                {"name": item.get("name"), "skipped": True, "reason": "no git identity"}
            )
            continue
        identity = registry.identity_for(item)
        if registry.find(identity) is not None:
            results.append({"owner": item["owner"], "repo": item["repo"], "skipped": True})
            continue
        result = _register_one(item)
        results.append(result)
        if result["ok"]:
            registered += 1
    return web.json_response(
        {
            "folder": folder,
            "radar_available": radar_ok,
            "registered": registered,
            "results": results,
        }
    )


async def _pick_folder(request: web.Request, ctx: Any = None) -> web.Response:
    # The native dialog blocks its thread for as long as it is open; keep the
    # gateway's event loop free while the user is choosing.
    try:
        path = await asyncio.to_thread(picker.pick_folder)
    except Exception as exc:  # noqa: BLE001
        return web.json_response({"error": f"folder picker failed: {exc}"}, status=500)
    return web.json_response({"folder": path})


async def _registry(request: web.Request, ctx: Any = None) -> web.Response:
    entries = registry.load()
    radar_ok = radar.available()
    if radar_ok:
        for e in entries:
            e["connected"] = radar.is_repo_connected(
                str(e.get("owner") or ""),
                str(e.get("repo") or ""),
                str(e.get("provider") or "github"),
                str(e.get("host") or "github.com"),
            )
    return web.json_response({"radar_available": radar_ok, "entries": entries})


def register_routes(ctx: Any) -> list[_host.Route]:
    """The ``backend.hooks.routes`` hook: bind *ctx* and return the route records."""
    _host.bind(ctx)
    return [
        _host.Route("POST", "scan", _scan),
        _host.Route("POST", "register", _register),
        _host.Route("POST", "register-all", _register_all),
        _host.Route("POST", "pick-folder", _pick_folder),
        _host.Route("GET", "registry", _registry),
    ]

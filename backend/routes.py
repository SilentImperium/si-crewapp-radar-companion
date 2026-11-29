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
from typing import Any

from aiohttp import web

from . import _host, picker, radar, registry, scanner

logger = logging.getLogger("kirocrew.app.si-crewapp-radar-companion")

_IDENTITY_KEYS = ("provider", "host", "owner", "repo")


def _identity(entry: dict[str, Any]) -> str:
    return "|".join(str(entry.get(k) or "") for k in _IDENTITY_KEYS)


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


async def _scan(request: web.Request, ctx: Any = None) -> web.Response:
    body = await _body(request)
    folder = str(body.get("folder") or "").strip()
    if not folder:
        return web.json_response({"error": "folder is required"}, status=400)
    found = scanner.scan_folder(folder)
    radar_ok = radar.available()

    repos: list[dict[str, Any]] = []
    present: list[str] = []
    for item in found:
        identity = _identity(item)
        registered = registry.find(identity) is not None
        if radar_ok:
            connected = radar.is_repo_connected(
                item["owner"], item["repo"], item["provider"], item["host"]
            )
            crews = radar.existing_crews(
                item["owner"], item["repo"], item["provider"], item["host"]
            )
        else:
            connected, crews = False, []
        repos.append(
            {
                **item,
                "registered": registered,
                "connected": connected,
                "crew_count": len(crews),
                "crew_id": str(crews[0].get("id") or "") if crews else None,
            }
        )
        present.append(identity)

    # mark any previously-registered entry whose folder is no longer present as stale
    gone = [
        _identity(e)
        for e in registry.load()
        if _identity(e) not in set(present)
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
        identity = _identity(item)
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

"""Scan a folder of local git clones and parse each clone's origin into a repo key.

Each immediate subdirectory of the scan root is treated as one local clone. The
clone's origin URL is read from its ``.git`` (a file for worktrees, a directory
otherwise) and parsed into a ``{provider, host, owner, repo}`` identity.

Parsing is done locally so a scan always works, even when Issue Radar is not
running. When Issue Radar *is* running the caller (the routes) can refine the
identity with its own ``provider.parse_repo_url``; this module's local parse is
the baseline that keeps scanning available in all cases.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_GITHUB = "github"
_GITLAB = "gitlab"
_AZURE = "azure"


def _read_origin_url(clone_dir: Path) -> str | None:
    """The clone's origin remote URL, or ``None`` when there is no origin."""
    git = clone_dir / ".git"
    if git.is_file():
        # a worktree's .git is a FILE: "gitdir: /abs/path"
        text = git.read_text(encoding="utf-8", errors="replace").strip()
        if not text.startswith("gitdir:"):
            return None
        real = Path(text.split(":", 1)[1].strip())
        common = real / "commondir"
        git_dir = common if common.is_file() else real
        cfg = git_dir / "config"
    elif git.is_dir():
        cfg = git / "config"
    else:
        return None
    if not cfg.is_file():
        return None
    try:
        lines = cfg.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    in_origin = False
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_origin = s.lower() == '[remote "origin"]'
            continue
        if in_origin and s.lower().startswith("url"):
            return s.split("=", 1)[1].strip()
    return None


def _parse_remote(url: str) -> dict[str, str] | None:
    """A local best-effort parse of a git remote into ``{provider, host, owner, repo}``.

    Handles the three forges Issue Radar supports (GitHub, GitLab, Azure DevOps),
    in both ``https://`` and ``git@host:owner/repo`` forms. An unrecognised host
    keeps its host and falls back to the GitHub provider (Issue Radar's legacy
    default), so the identity stays stable and the user can correct it.
    """
    u = (url or "").strip()
    if not u:
        return None
    if u.startswith("git@"):
        host, _, rest = u[4:].partition(":")
        host = host.lower()
        rest = rest.strip()
    else:
        host = (urlparse(u).hostname or "").lower().rstrip(".")
        rest = (urlparse(u).path or "").lstrip("/")
    if rest.endswith(".git"):
        rest = rest[: -4]
    if not host or not rest:
        return None
    parts = rest.split("/")

    # Azure: dev.azure.com/<org>/<project>/_git/<repo>
    if host in ("dev.azure.com", "visualstudio.com") and len(parts) >= 4 and parts[2].lower() == "_git":
        return {"provider": _AZURE, "host": "dev.azure.com", "owner": parts[0], "repo": parts[3]}

    if len(parts) >= 2:
        owner, repo = parts[0], parts[1]
        if host == "github.com":
            provider = _GITHUB
        elif host.startswith("gitlab"):
            # gitlab.com and any self-hosted gitlab.<domain>
            provider = _GITLAB
        else:
            provider = _GITHUB  # unrecognised host: keep the host, default the provider
        return {"provider": provider, "host": host, "owner": owner, "repo": repo}
    return None


def _is_repo(clone_dir: Path) -> bool:
    """True when *clone_dir* is a git work tree (a ``.git`` dir, or a worktree file)."""
    git = clone_dir / ".git"
    return git.is_dir() or git.is_file()


def scan_folder(folder: str) -> list[dict[str, Any]]:
    """Every immediate subdirectory of *folder*, with its git state and identity.

    Each result carries the local fields (``folder``, ``name``, ``url``), a
    ``git`` block (``is_repo``, ``has_origin``, ``url``) and -- when the origin
    parses -- the identity (``provider``, ``host``, ``owner``, ``repo``). Plain
    folders and repos without a parseable origin are still returned (with a
    ``git`` block and no identity) so the caller can surface their health.
    """
    root = Path(folder)
    if not root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        url = _read_origin_url(child)
        item: dict[str, Any] = {
            "folder": str(child),
            "name": child.name,
            "url": url,
            "git": {"is_repo": _is_repo(child), "has_origin": bool(url), "url": url},
        }
        key = _parse_remote(url) if url else None
        if key:
            item.update(key)
        out.append(item)
    return out

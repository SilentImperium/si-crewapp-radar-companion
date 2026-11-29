"""Native folder picker for SI Radar Companion (no third-party deps).

The gateway runs in the user's desktop session, so a modal OS dialog is the
right way to let the user choose a folder of clones without typing a path.
Each platform uses only what ships with the OS runtime:

- Windows: ``BrowseForFolderW`` via ctypes (shell32)
- macOS:   ``osascript`` "choose folder"
- Linux:   ``zenity --directory`` (fallback ``kdialog``)

The picker blocks the calling thread while the dialog is open; the route calls
it through ``asyncio.to_thread`` so the gateway's event loop keeps serving.
"""

from __future__ import annotations

import subprocess
import sys

_TIMEOUT = 300  # seconds: a user may take their time, but never block forever
_PROMPT = "Choose a folder of local git clones"


def pick_folder() -> str | None:
    """Open a native folder picker.

    Returns the chosen path, or ``None`` when the user cancelled (or no picker
    is available on this platform).
    """
    if sys.platform.startswith("win"):
        return _pick_windows()
    if sys.platform == "darwin":
        return _pick_macos()
    return _pick_linux()


def _pick_windows() -> str | None:
    import ctypes
    from ctypes import wintypes

    class _BrowseInfo(ctypes.Structure):
        # BROWSEINFO: title and message callback are C unions - one slot each.
        _fields_ = [
            ("hOwner", wintypes.HWND),
            ("pidl", wintypes.LPVOID),
            ("lpszTitle", wintypes.LPCWSTR),
            ("ulFlags", wintypes.UINT),
            ("lpfn", ctypes.c_void_p),
            ("lParam", wintypes.LPARAM),
            ("iImage", ctypes.c_int),
        ]

    BIF_RETURNONLYFSDIRS = 0x0001
    BIF_NEWDIALOGSTYLE = 0x0020

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.SHBrowseForFolderW.restype = wintypes.LPVOID
    shell32.SHBrowseForFolderW.argtypes = [
        ctypes.POINTER(_BrowseInfo),
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    shell32.SHGetPathFromIDListW.argtypes = [wintypes.LPVOID, ctypes.c_wchar_p]
    shell32.SHGetPathFromIDListW.restype = int
    free = ctypes.windll.ole32.CoTaskMemFree
    free.argtypes = [ctypes.c_void_p]

    info = _BrowseInfo()
    info.lpszTitle = _PROMPT
    info.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE
    pidl = shell32.SHBrowseForFolderW(ctypes.byref(info), None, None)
    if not pidl:
        return None  # user cancelled

    path = ctypes.create_unicode_buffer(32768)
    ok = shell32.SHGetPathFromIDListW(pidl, path)
    free(pidl)
    return path.value if ok else None


def _pick_macos() -> str | None:
    script = f'POSIX path of (choose folder with prompt "{_PROMPT}")'
    proc = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
        timeout=_TIMEOUT,
    )
    if proc.returncode != 0:
        return None  # user cancelled (-128) or osascript missing
    return proc.stdout.strip() or None


def _pick_linux() -> str | None:
    import shutil

    for cmd in (["zenity", "--directory"], ["kdialog", "--getexistingdirectory"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=_TIMEOUT)
        except Exception:  # noqa: BLE001 - a broken dialog binary is just "no picker"
            return None
        return proc.stdout.strip() or None
    return None

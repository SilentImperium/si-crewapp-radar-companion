"""Native folder picker for SI Radar Companion (no third-party deps).

The gateway runs in the user's desktop session, so a modal OS dialog is the
right way to let the user choose a folder of clones without typing a path.
Each platform uses only what ships with the OS runtime:

- Windows: ``IFileOpenDialog`` (the modern COM folder picker) via ctypes. The
  legacy ``SHBrowseForFolderW`` dialog does not render from the gateway's
  spawned, message-pump-less worker thread, so this uses the COM API whose
  ``Show()`` runs its own modal loop and works from any thread.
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
    """Open the native folder picker via the modern ``IFileOpenDialog`` COM API.

    ``Show()`` is modal and pumps its own messages, so the dialog renders even
    though the gateway calls this from a worker thread with no message loop
    (the legacy ``SHBrowseForFolderW`` does not, which is why it silently
    never popped up). Pure ctypes + the OS runtime: no third-party deps.
    """
    import ctypes
    from ctypes import wintypes

    # IFileOpenDialog vtable slots we use (0-based, after IUnknown's 3):
    #   2 Release, 3 Show, 6 SetTitle, 15 GetResult(IShellItem**), 18 SetOptions
    # IShellItem: 5 GetDisplayName.
    class _VT(ctypes.Structure):
        _fields_ = [(f"f{i}", ctypes.c_void_p) for i in range(32)]

    class _Iface(ctypes.Structure):
        _fields_ = [("vt", ctypes.POINTER(_VT))]

    def _fn(vt: _VT, idx: int, restype, *argtypes):
        return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vt.f[idx])

    CLSCTX_INPROC_SERVER = 1
    FOS_PICKFOLDERS = 0x00000020
    SIGD_FILESYSTEMPATH = 0x00000004
    CLSID_FileOpenDialog = ctypes.GUID(
        0xDC1C5A9C, 0x184D, 0x4661,
        bytes.fromhex("8C5309BF6FB98460"),
    )
    IID_IFileDialog = ctypes.GUID(
        0x00000108, 0x0000, 0x0000,
        bytes.fromhex("C000000000000046"),
    )

    ole32 = ctypes.windll.ole32
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    ole32.CoCreateInstance.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

    dlg = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(
        ctypes.byref(CLSID_FileOpenDialog), ctypes.byref(IID_IFileDialog),
        CLSCTX_INPROC_SERVER, ctypes.byref(dlg),
    )
    if hr != 0 or not dlg.value:
        return None  # COM unavailable

    vt = _Iface.from_address(dlg.value).vt.contents

    # Bring the dialog to the front. We run on a message-pump-less worker
    # thread (asyncio.to_thread) that does not own the foreground, so a bare
    # Show(None) lands behind the other windows. Release the foreground lock
    # and temporarily attach our input queue to the foreground thread so
    # SetForegroundWindow is honored, then pass that window as the dialog's
    # owner so it is modal to -- and rises with -- the window the user is on.
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetConsoleWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.AttachThreadInput.argtypes = [
        wintypes.DWORD, wintypes.DWORD, wintypes.BOOL,
    ]
    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT, wintypes.UINT, wintypes.UINT, wintypes.UINT,
    ]
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
    ]
    owner = user32.GetForegroundWindow() or user32.GetConsoleWindow()
    if owner:
        user32.SystemParametersInfoW(0x200E, 0, 0, 0)  # SPI_SETFOREGROUNDLOCKTIMEOUT
        fg = wintypes.DWORD()
        user32.GetWindowThreadProcessId(owner, ctypes.byref(fg))
        me = kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(me, fg, True)
        user32.SetForegroundWindow(owner)
        user32.BringWindowToTop(owner)
        user32.AttachThreadInput(me, fg, False)

    try:
        _fn(vt, 18, wintypes.LONG, wintypes.DWORD)(dlg.value, FOS_PICKFOLDERS)
        _fn(vt, 6, wintypes.LONG, wintypes.LPCWSTR)(dlg.value, _PROMPT)

        # Modal: blocks (pumping its own loop) until the user picks or cancels.
        if _fn(vt, 3, wintypes.LONG, wintypes.HWND)(dlg.value, owner or None) != 0:
            return None

        item = ctypes.c_void_p()
        if _fn(vt, 15, wintypes.LONG, ctypes.POINTER(ctypes.c_void_p))(
            dlg.value, ctypes.byref(item)
        ) != 0 or not item.value:
            return None  # cancelled

        itvt = _Iface.from_address(item.value).vt.contents
        name = wintypes.LPWSTR()
        hr = _fn(itvt, 5, wintypes.LONG, wintypes.DWORD,
                 ctypes.POINTER(wintypes.LPWSTR))(
            item.value, SIGD_FILESYSTEMPATH, ctypes.byref(name)
        )
        ole32.CoTaskMemFree(item)
        if hr != 0 or not name.value:
            return None
        path = name.value
        ole32.CoTaskMemFree(name)
        return path
    finally:
        _fn(vt, 2, ctypes.c_uint)(dlg.value)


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

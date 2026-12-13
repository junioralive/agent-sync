"""Everything that differs between macOS and Windows (and Linux, where it costs nothing), in one place."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
TMP = tempfile.gettempdir()

if WINDOWS:
    import msvcrt
else:
    import fcntl


def quiet_subprocesses() -> None:
    """On Windows, keep the commands agent-sync runs in the background from flashing console windows."""
    if not WINDOWS or getattr(subprocess.Popen, "agent_sync_quiet", False):
        return
    base = subprocess.Popen

    class QuietPopen(base):
        agent_sync_quiet = True

        def __init__(self, *args, **kwargs):
            kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
            super().__init__(*args, **kwargs)

    subprocess.Popen = QuietPopen  # subprocess.run() creates its processes through this name


def try_lock(f) -> bool:
    """Take an exclusive lock on an open file without waiting. False if another process holds it."""
    try:
        if WINDOWS:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def open_url(url: str) -> None:
    """Open a link with the app registered for it (claude://, codex://, http://)."""
    if url.startswith("http"):
        webbrowser.open(url)
    elif WINDOWS:
        os.startfile(url)  # noqa: the Windows equivalent of macOS `open`
    elif MAC:
        subprocess.run(["open", url])
    else:
        subprocess.run(["xdg-open", url])


def app_running(name: str) -> bool:
    """True if the desktop app with this name (e.g. "Claude") is running."""
    try:
        if WINDOWS:
            out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}.exe", "/NH"],
                                 capture_output=True, text=True, timeout=20).stdout
            return f"{name.lower()}.exe" in out.lower()
        return subprocess.run(["pgrep", "-xq", name], timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def claude_app_dir(home: Path) -> Path:
    """Where the Claude desktop app keeps its data."""
    if WINDOWS:
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Claude"
    if MAC:
        return home / "Library" / "Application Support" / "Claude"
    return Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "Claude"


def is_link(p: Path) -> bool:
    """A symlink, or on Windows also a directory junction."""
    if p.is_symlink():
        return True
    is_junction = getattr(p, "is_junction", None)  # Python 3.12+
    return bool(WINDOWS and is_junction and is_junction())


def link_dir(src: Path, dst: Path) -> None:
    """Link a folder. On Windows a symlink needs Developer Mode, so fall back to a junction, which does not."""
    try:
        dst.symlink_to(src, target_is_directory=True)
    except OSError:
        if not WINDOWS:
            raise
        import _winapi
        _winapi.CreateJunction(str(src), str(dst))

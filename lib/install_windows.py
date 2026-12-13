"""Install or remove agent-sync on Windows. Run through install.cmd and uninstall.cmd.

    install.cmd [--auto-sidebar] [--with-skills] [--with-instructions] [--no-schedule] [--no-hook]
    uninstall.cmd [--purge]

What it changes, all for the current user only (no administrator rights needed):
  - settings in %USERPROFILE%\\.config\\agent-sync\\config.json
  - the `agent-sync` command: %USERPROFILE%\\.local\\bin\\agent-sync.cmd, and that folder added to your PATH
  - Claude Code hooks in %USERPROFILE%\\.claude\\settings.json (backed up first)
  - a Task Scheduler task "agent-sync" that syncs every 2 minutes, without a window
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

HOME = Path.home()
REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "bin" / "agent-sync"
CONFIG = HOME / ".config" / "agent-sync" / "config.json"
STATE = HOME / ".local" / "state" / "agent-sync"
BIN = HOME / ".local" / "bin"
SHIM = BIN / "agent-sync.cmd"
SETTINGS = HOME / ".claude" / "settings.json"
TASK = "agent-sync"
HOOK_MARKERS = ('/bin/agent-sync" sync', '/bin/tandem" sync')  # same as the macOS installer
DEFAULTS = {"skills": False, "instructions": False, "skip_skills": [], "quiet_minutes": 2, "auto_sidebar": False}


def say(msg: str) -> None:
    print(msg, flush=True)


def windowless_python() -> Path:
    """pythonw.exe runs a script without opening a console window."""
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return w if w.exists() else exe


def fwd(p: Path) -> str:
    """A path with forward slashes: Windows accepts it, and so does any shell Claude Code runs hooks in."""
    return str(p).replace("\\", "/")


# ------------------------------------------------------------------ settings
def write_config(path: Path, skills: bool, instructions: bool, auto_sidebar: bool) -> dict:
    cfg = dict(DEFAULTS)
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    if skills:
        cfg["skills"] = True
    if instructions:
        cfg["instructions"] = True
    if auto_sidebar:
        cfg["auto_sidebar"] = True
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return cfg


# ------------------------------------------------------------------ Claude Code hooks
def add_hooks(path: Path, command: str) -> Path:
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    backup = path.with_name(path.name + ".agent-sync.bak")
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
    for event in ("SessionStart", "Stop"):
        groups = settings.setdefault("hooks", {}).setdefault(event, [])
        _drop_ours(groups)
        groups.append({"hooks": [{"type": "command", "command": command, "async": True}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return backup


def remove_hooks(path: Path) -> None:
    if not path.exists():
        return
    settings = json.loads(path.read_text(encoding="utf-8"))
    hooks = settings.get("hooks", {})
    for event in ("SessionStart", "Stop"):
        groups = hooks.get(event, [])
        _drop_ours(groups)
        if not groups:
            hooks.pop(event, None)
    if "hooks" in settings and not settings["hooks"]:
        settings.pop("hooks")
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def _drop_ours(groups: list) -> None:
    for g in groups:
        g["hooks"] = [h for h in g.get("hooks", []) if not any(k in h.get("command", "") for k in HOOK_MARKERS)]
    groups[:] = [g for g in groups if g.get("hooks")]


# ------------------------------------------------------------------ the command
def write_shim(shim: Path, python: Path, script: Path) -> None:
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text("@echo off\r\nrem agent-sync launcher (installed by install.cmd)\r\n"
                    f'"{python}" "{script}" %*\r\n', encoding="utf-8")


def _user_path() -> str:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        try:
            return winreg.QueryValueEx(k, "Path")[0]
        except FileNotFoundError:
            return ""


def _set_user_path(value: str) -> None:
    import ctypes
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ, value)
    # Tell Windows the environment changed, so new terminals see the new PATH.
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, None)


def path_with(current: str, folder: Path) -> str | None:
    """PATH with folder added, or None if it is already there."""
    parts = [p for p in current.split(";") if p]
    if any(os.path.normcase(os.path.expandvars(p)).rstrip("\\/") == os.path.normcase(str(folder)) for p in parts):
        return None
    return ";".join(parts + [str(folder)])


def path_without(current: str, folder: Path) -> str | None:
    parts = [p for p in current.split(";") if p]
    keep = [p for p in parts if os.path.normcase(os.path.expandvars(p)).rstrip("\\/") != os.path.normcase(str(folder))]
    return None if keep == parts else ";".join(keep)


# ------------------------------------------------------------------ background sync
def task_xml(python: Path, script: Path, workdir: Path, user: str, start: datetime) -> str:
    """A Task Scheduler task: every 2 minutes, also on battery, never two at once, no window."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>agent-sync: keep Codex and Claude Code chats in sync</Description></RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{start.strftime("%Y-%m-%dT%H:%M:%S")}</StartBoundary>
      <Enabled>true</Enabled>
      <Repetition><Interval>PT2M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>7</Priority>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(str(python))}</Command>
      <Arguments>{escape(f'"{script}" sync --quiet')}</Arguments>
      <WorkingDirectory>{escape(str(workdir))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def schtasks(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True)


def install_task(python: Path) -> None:
    user = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".lstrip("\\")
    xml = task_xml(python, SCRIPT, REPO, user, datetime.now())
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "agent-sync-task.xml"
        f.write_text(xml, encoding="utf-16")
        r = schtasks("/Create", "/F", "/TN", TASK, "/XML", str(f))
    if r.returncode != 0:
        say(f"  Background sync: could not create the task ({(r.stderr or r.stdout).strip()})")
        return
    schtasks("/Run", "/TN", TASK)
    say(f'  Background sync: every 2 minutes, first run now (Task Scheduler, task "{TASK}")')


# ------------------------------------------------------------------ install / uninstall
def install(opts: set[str]) -> int:
    say(f"Installing agent-sync from {REPO}")
    say(f"  Python: {sys.executable}")
    if sys.version_info < (3, 14):
        say("  Note: Codex stores most chats compressed. Python 3.14 or newer reads them; "
            "with an older Python, install zstd and put it on your PATH.")
    if not shutil.which("codex"):
        say("  Note: the 'codex' command was not found. Claude -> Codex sync needs it (npm i -g @openai/codex).")
    if not (HOME / ".claude").is_dir():
        say("  Note: %USERPROFILE%\\.claude does not exist yet. Open Claude Code once first.")
    if not (HOME / ".codex").is_dir():
        say("  Note: %USERPROFILE%\\.codex does not exist yet. Open Codex once first.")
    STATE.mkdir(parents=True, exist_ok=True)

    cfg = write_config(CONFIG, "--with-skills" in opts, "--with-instructions" in opts, "--auto-sidebar" in opts)
    on = lambda k: "on" if cfg.get(k) else "off"
    say(f"  Settings: {CONFIG} (skills {on('skills')}, instructions {on('instructions')}, "
        f"new chats into Claude sidebar {on('auto_sidebar')})")

    write_shim(SHIM, Path(sys.executable), SCRIPT)
    new_path = path_with(_user_path(), BIN)
    if new_path is not None:
        (STATE / "path-before-install.txt").write_text(_user_path(), encoding="utf-8")
        _set_user_path(new_path)
        say(f"  Command: {SHIM} (folder added to your PATH; open a new terminal to use it)")
    else:
        say(f"  Command: {SHIM}")

    pyw = windowless_python()
    if "--no-hook" not in opts:
        backup = add_hooks(SETTINGS, f'"{fwd(pyw)}" "{fwd(SCRIPT)}" sync --quiet')
        say(f"  Claude Code hooks: sync when a session starts and after each reply ({SETTINGS}; backup {backup.name})")
    else:
        remove_hooks(SETTINGS)

    schtasks("/Delete", "/TN", TASK, "/F")
    if "--no-schedule" not in opts:
        install_task(pyw)
    say("\nDone. In a new terminal, try:  agent-sync status   or   agent-sync dashboard")
    return 0


def remove_instruction_blocks(path: Path) -> None:
    if not path.exists():
        return
    t = path.read_text(encoding="utf-8")
    t = re.sub(r"\n*<!-- (?:agent-sync|tandem):begin.*?<!-- (?:agent-sync|tandem):end -->\n?", "\n", t, flags=re.S)
    path.write_text(t.rstrip() + "\n", encoding="utf-8")


def remove_skill_links() -> None:
    sys.path.insert(0, str(REPO / "lib"))
    import oscompat as OS
    for folder in (HOME / ".claude" / "skills", HOME / ".agents" / "skills"):
        if not folder.is_dir():
            continue
        for d in folder.iterdir():
            if not OS.is_link(d):
                continue
            target = os.path.normcase(os.path.realpath(d)).replace("\\", "/")
            if any(k in target for k in ("/.codex/skills/", "/.agents/skills/", "/.claude/skills/")):
                if d.is_symlink():
                    d.unlink()  # removes the link only, never what it points to
                else:
                    os.rmdir(d)  # a junction: also removes only the link


def uninstall(opts: set[str]) -> int:
    schtasks("/Delete", "/TN", TASK, "/F")
    if SHIM.exists() and "agent-sync launcher" in SHIM.read_text(encoding="utf-8", errors="replace"):
        SHIM.unlink()
    try:
        # Take the folder off PATH only if this installer put it there and nothing else lives in it.
        new_path = path_without(_user_path(), BIN)
        if new_path is not None and (STATE / "path-before-install.txt").exists() and not any(BIN.iterdir()):
            _set_user_path(new_path)
    except OSError:
        pass
    remove_hooks(SETTINGS)
    for f in (HOME / ".claude" / "CLAUDE.md", HOME / ".codex" / "AGENTS.md"):
        remove_instruction_blocks(f)
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if cfg.get("skills"):
        remove_skill_links()
    if "--purge" in opts:
        shutil.rmtree(CONFIG.parent, ignore_errors=True)
        shutil.rmtree(STATE, ignore_errors=True)
        say("agent-sync removed, settings and state deleted. Your chats were not changed.")
    else:
        say(f"agent-sync removed. Settings and state kept in {CONFIG.parent} and {STATE}.")
        say("Your chats were not changed.")
    return 0


def main(argv: list[str]) -> int:
    if os.name != "nt":
        sys.exit("This installer is for Windows. On macOS, run ./install.sh")
    if sys.version_info < (3, 10):
        sys.exit("agent-sync needs Python 3.10 or newer (https://www.python.org/downloads/).")
    if not argv or argv[0] not in ("install", "uninstall"):
        sys.exit(__doc__)
    opts = set(argv[1:])
    known = {"--auto-sidebar", "--with-skills", "--with-instructions", "--no-schedule", "--no-hook", "--purge"}
    if opts - known or opts & {"-h", "--help"}:
        sys.exit(__doc__)
    return install(opts) if argv[0] == "install" else uninstall(opts)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

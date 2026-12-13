#!/usr/bin/env bash
# Install agent-sync for the current user. Run it again at any time: it only updates what it owns.
#
#   ./install.sh                      sync chats both ways (the default)
#   ./install.sh --with-skills        also share skills between Claude Code and Codex (symlinks)
#   ./install.sh --with-instructions  also mirror ~/.claude/CLAUDE.md <-> ~/.codex/AGENTS.md
#   ./install.sh --no-schedule        no background sync every 15 minutes (launchd)
#   ./install.sh --no-hook            no sync when a Claude Code session starts
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
SKILLS="" INSTRUCTIONS="" SCHEDULE=1 HOOK=1
for arg in "$@"; do
  case "$arg" in
    --with-skills) SKILLS=true ;;
    --with-instructions) INSTRUCTIONS=true ;;
    --no-schedule) SCHEDULE=0 ;;
    --no-hook) HOOK=0 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

if [ "$(uname)" != "Darwin" ]; then
  echo "agent-sync needs macOS: it works with the Claude and Codex desktop apps there." >&2
  exit 1
fi

PY=""
for cand in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  p="$(command -v "$cand" 2>/dev/null)" || continue
  if "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$p"; break; fi
done
if [ -z "$PY" ]; then
  echo "agent-sync needs Python 3.10 or newer (python.org or 'brew install python')." >&2
  exit 1
fi

echo "Installing agent-sync from $REPO"
echo "  Python: $PY"
if ! "$PY" -c 'import compression.zstd' 2>/dev/null && ! command -v zstd >/dev/null; then
  echo "  Note: Codex stores most chats compressed. Install zstd ('brew install zstd') or use Python 3.14+."
fi
CODEX_BIN="$(command -v codex 2>/dev/null || true)"
if [ -z "$CODEX_BIN" ]; then
  echo "  Note: the 'codex' command was not found. Claude -> Codex sync needs it (npm i -g @openai/codex)."
fi
[ -d "$HOME/.claude" ] || echo "  Note: ~/.claude does not exist yet. Open Claude Code once first."
[ -d "$HOME/.codex" ] || echo "  Note: ~/.codex does not exist yet. Open Codex once first."

STATE="$HOME/.local/state/agent-sync"
mkdir -p "$STATE" "$HOME/.config/agent-sync" "$HOME/.local/bin"

# Settings: created with the chosen options; on a reinstall only the options given change.
"$PY" - "$HOME/.config/agent-sync/config.json" "$SKILLS" "$INSTRUCTIONS" <<'PY'
import json, sys
from pathlib import Path
path, skills, instructions = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
cfg = {"skills": False, "instructions": False, "skip_skills": [], "quiet_minutes": 10}
if path.exists():
    cfg.update(json.loads(path.read_text()))
if skills:
    cfg["skills"] = True
if instructions:
    cfg["instructions"] = True
path.write_text(json.dumps(cfg, indent=2) + "\n")
print(f"  Settings: {path} (skills {'on' if cfg['skills'] else 'off'}, instructions {'on' if cfg['instructions'] else 'off'})")
PY

# The command: a small wrapper, so the right Python runs it whatever `python3` is.
cat > "$HOME/.local/bin/agent-sync" <<EOF
#!/bin/sh
# agent-sync launcher (installed by $REPO/install.sh)
exec "$PY" "$REPO/bin/agent-sync" "\$@"
EOF
chmod +x "$HOME/.local/bin/agent-sync"
echo "  Command: ~/.local/bin/agent-sync"

# Sync when a Claude Code session starts (runs in the background, never delays the session).
if [ "$HOOK" = 1 ]; then
  "$PY" - "$HOME/.claude/settings.json" "\"$PY\" \"$REPO/bin/agent-sync\" sync --quiet" <<'PY'
import json, shutil, sys
from pathlib import Path
path, command = Path(sys.argv[1]), sys.argv[2]
settings = json.loads(path.read_text()) if path.exists() else {}
backup = path.with_name(path.name + ".agent-sync.bak")
if path.exists() and not backup.exists():
    shutil.copy2(path, backup)
groups = settings.setdefault("hooks", {}).setdefault("SessionStart", [])
for g in groups:  # drop an older agent-sync entry (another path or Python), keep everything else
    g["hooks"] = [h for h in g.get("hooks", []) if not any(k in h.get("command", "") for k in ('/bin/agent-sync" sync', '/bin/tandem" sync'))]
groups[:] = [g for g in groups if g.get("hooks")]
groups.append({"hooks": [{"type": "command", "command": command, "async": True}]})
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(settings, indent=2) + "\n")
print(f"  Claude Code hook: sync on session start ({path}; backup {backup.name})")
PY
fi

# Background sync every 15 minutes.
PLIST="$HOME/Library/LaunchAgents/local.agent-sync.plist"
launchctl bootout "gui/$(id -u)/local.agent-sync" 2>/dev/null || true
if [ "$SCHEDULE" = 1 ]; then
  BINPATH="$HOME/.local/bin"
  for tool in codex node zstd; do
    t="$(command -v "$tool" 2>/dev/null || true)"
    [ -n "$t" ] && BINPATH="$BINPATH:$(dirname "$t")"
  done
  BINPATH="$BINPATH:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.agent-sync</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>$REPO/bin/agent-sync</string><string>sync</string><string>--quiet</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$BINPATH</string></dict>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
  <key>Nice</key><integer>10</integer>
  <key>LowPriorityIO</key><true/>
  <key>StandardOutPath</key><string>$STATE/launchd.out.log</string>
  <key>StandardErrorPath</key><string>$STATE/launchd.err.log</string>
</dict>
</plist>
EOF
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "  Background sync: every 15 minutes, first run now ($PLIST)"
else
  rm -f "$PLIST"
fi

echo
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "Add ~/.local/bin to your PATH to use the command, e.g.: echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc" ;;
esac
echo "Done. Try:  agent-sync status   or   agent-sync dashboard"

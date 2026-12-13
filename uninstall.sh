#!/usr/bin/env bash
# Remove agent-sync's automation. Your chats stay: originals are never touched, and the copies agent-sync
# made (Claude chats from Codex, Codex chats from Claude) remain usable on their own.
#
#   ./uninstall.sh          remove the command, the hook, the background job, mirrored blocks, skill links
#   ./uninstall.sh --purge  also delete agent-sync's settings and state (~/.config/agent-sync, ~/.local/state/agent-sync)
set -euo pipefail
PURGE=0
[ "${1:-}" = "--purge" ] && PURGE=1
PY="$(command -v python3)"

launchctl bootout "gui/$(id -u)/local.agent-sync" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/local.agent-sync.plist"
if [ -f "$HOME/.local/bin/agent-sync" ] && grep -q "agent-sync launcher" "$HOME/.local/bin/agent-sync"; then
  rm -f "$HOME/.local/bin/agent-sync"
fi

# The Claude Code hook entries (SessionStart and Stop).
"$PY" - "$HOME/.claude/settings.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
if path.exists():
    s = json.loads(path.read_text())
    for event in ("SessionStart", "Stop"):
        groups = s.get("hooks", {}).get(event, [])
        for g in groups:
            g["hooks"] = [h for h in g.get("hooks", []) if not any(k in h.get("command", "") for k in ('/bin/agent-sync" sync', '/bin/tandem" sync'))]
        groups[:] = [g for g in groups if g.get("hooks")]
        if not groups:
            s.get("hooks", {}).pop(event, None)
    if "hooks" in s and not s["hooks"]:
        s.pop("hooks")
    path.write_text(json.dumps(s, indent=2) + "\n")
PY

# Mirrored instruction blocks (only the marked blocks; your own text stays).
for f in "$HOME/.claude/CLAUDE.md" "$HOME/.codex/AGENTS.md"; do
  [ -f "$f" ] || continue
  "$PY" - "$f" <<'PY'
import re, sys
p = sys.argv[1]
t = open(p, encoding="utf-8").read()
t = re.sub(r"\n*<!-- (?:agent-sync|tandem):begin.*?<!-- (?:agent-sync|tandem):end -->\n?", "\n", t, flags=re.S)
open(p, "w", encoding="utf-8").write(t.rstrip() + "\n")
PY
done

# Skill links between the two apps (links only; real skill folders stay).
if [ -f "$HOME/.config/agent-sync/config.json" ] && grep -q '"skills": true' "$HOME/.config/agent-sync/config.json"; then
  for d in "$HOME"/.claude/skills/* "$HOME"/.agents/skills/*; do
    [ -L "$d" ] || continue
    case "$(readlink "$d")" in */.codex/skills/*|*/.agents/skills/*|*/.claude/skills/*) rm "$d" ;; esac
  done
fi

if [ "$PURGE" = 1 ]; then
  rm -rf "$HOME/.config/agent-sync" "$HOME/.local/state/agent-sync"
  echo "agent-sync removed, settings and state deleted. Your chats were not changed."
else
  echo "agent-sync removed. Settings and state kept in ~/.config/agent-sync and ~/.local/state/agent-sync."
  echo "Your chats were not changed. Duplicate copies agent-sync set aside, if any, are in ~/.local/state/agent-sync/superseded."
fi

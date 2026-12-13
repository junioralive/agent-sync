# agent-sync

Keep your **Codex** and **Claude Code** chats in sync, both ways, on your own Mac.

Start a task in Codex, continue it in Claude Code, and go back again. agent-sync copies every Codex
chat into Claude Code as a real Claude chat with its history, and every Claude Code chat into
Codex. When either side gets new messages, they are added to the same chat on the other side.
A drag-and-drop dashboard shows everything side by side.

Everything stays on your machine. agent-sync makes no network requests of its own and stores no
passwords or keys.

> agent-sync is an independent project. It is not made by, affiliated with or endorsed by Anthropic
> or OpenAI. It reads the chat files both apps keep on disk, and those formats can change with an
> app update.

## What it does

| | Codex → Claude Code | Claude Code → Codex |
|---|---|---|
| How | Writes each Codex chat as a native Claude Code session (`~/.claude/projects`) | Uses Codex's own importer (the `codex app-server` API) |
| New messages | Added to the end of the same Claude chat, also after you continued it in Claude | Added to the same Codex chat, until someone replies inside that Codex copy (see [Limits](#limits)) |
| Chat titles and folders | Kept | Kept |
| Tool calls | Shown as readable `[Codex tool: …]` blocks | Converted by Codex |

Optional extras, off unless you turn them on:

- **Skills:** share skills between `~/.claude/skills` and `~/.agents/skills` (read by Codex), as links.
- **Instructions:** mirror your global `~/.claude/CLAUDE.md` into `~/.codex/AGENTS.md` and the
  other way, inside clearly marked blocks.

## Requirements

- macOS
- Python 3.10 or newer (3.14+ reads Codex's compressed chats by itself; otherwise `brew install zstd`)
- Claude Code (the desktop app or the `claude` CLI) and Codex (the app or the `codex` CLI), each opened once

## Install

```bash
git clone https://github.com/junioralive/agent-sync.git ~/agent-sync
cd ~/agent-sync
./install.sh
```

Options: `--with-skills`, `--with-instructions`, `--no-schedule` (no sync every 15 minutes),
`--no-hook` (no sync when a Claude Code session starts). Run `./install.sh` again after a
`git pull`; it only changes what it owns.

The installer adds:

- the `agent-sync` command in `~/.local/bin`
- a background sync every 15 minutes (`~/Library/LaunchAgents/local.agent-sync.plist`)
- a Claude Code `SessionStart` hook that syncs in the background (backup of `settings.json` first)
- settings in `~/.config/agent-sync/config.json`

## Use

```bash
agent-sync dashboard            # drag-and-drop dashboard in your browser
agent-sync sync                 # sync now
agent-sync status               # what is synced, what is waiting
agent-sync list myapp           # find chats and their ids
agent-sync import-folder myapp  # add every chat of a project folder to the Claude desktop sidebar
agent-sync open-claude <id>     # open a chat in the Claude desktop app
agent-sync open-codex <id>      # open a chat in the Codex app
```

### The dashboard

Two columns, Codex and Claude Code, grouped by project folder like the apps' sidebars.

- **Drag a chat or a whole folder** onto the other column: onto Claude Code to add it to the
  Claude desktop sidebar, onto Codex to send it to Codex.
- **Tick several** and use the bar at the bottom.
- **Filters** for chats not yet in the Claude sidebar, chats started in Codex or in Claude, and
  chats Codex no longer updates.
- **Activity** shows what each sync did, in plain sentences.

It runs on `127.0.0.1` only. Every action needs a random token that changes each time it starts,
and requests from other web addresses are refused, so websites cannot trigger it. App icons are
read from the apps installed on your Mac; agent-sync ships no logos.

### The Claude desktop sidebar

The Claude desktop app lists only the chats it has opened or imported. agent-sync's chats are
always available to Claude Code (`claude --resume`), and you add them to the sidebar from the
dashboard or with `agent-sync import-folder`. Both use the app's own `claude://resume` link, so the
Claude window opens each chat once as it is added.

## Safety

- **Original chats are never deleted or rewritten.** agent-sync only writes the copies it made and
  adds messages to the end of a chat.
- **Open chats are left alone.** A chat open in Claude (desktop or CLI) is never written; its
  new messages wait for the next sync after it closes.
- **No duplicates or loops.** Copies are recognised by content and by each app's records:
  an unused copy is never sent back, and a chat Codex imported from Claude comes back only with
  the turns written inside Codex.
- **Superseded copies are kept.** When an older duplicate copy is replaced, it is moved to
  `~/.local/state/agent-sync/superseded`, not deleted.
- **Settings are backed up** (`*.agent-sync.bak`) before agent-sync first changes them.
- **Nothing leaves your Mac.** No telemetry, no accounts, no tokens copied between the apps.

## Limits

- **Codex keeps its original.** When you continue a Codex chat in Claude, Codex gets a second
  chat named "… · continued in Claude". Codex offers no way for another tool to add messages to
  its original chat, so agent-sync does not try.
- **Codex stops taking updates after a reply inside its copy.** Once someone replies inside
  Codex's copy of a Claude chat, Codex ignores further updates for it. That is Codex's rule,
  and it gives no error. New Codex messages still reach the Claude chat. When the Claude chat then
  gets messages that Codex is missing, the dashboard marks it "Codex not updating".
- **Very long Codex chats** keep their most recent 400,000 characters in Claude. The rest stays in Codex.
- **macOS only** for now.

## Uninstall

```bash
./uninstall.sh           # remove the command, hook, background job, mirrored blocks and skill links
./uninstall.sh --purge   # also delete agent-sync's settings and state
```

Your chats stay as they are, in both apps.

## How it works

- `bin/agent-sync`: the command and the sync logic.
- `vendor/leftoff`: [leftoff](https://github.com/ostiums/leftoff) by Vladimir Berestnev (MIT),
  which writes Codex chats as Claude Code sessions. agent-sync's changes are listed in
  [`vendor/leftoff/PATCHES.md`](vendor/leftoff/PATCHES.md).
- `lib/codex_rpc.py`: a small client for `codex app-server`, used for Codex's importer.
- `lib/dashboard`: the dashboard, using only the Python standard library.

Run the tests:

```bash
python3 -m unittest discover -s tests
TZ=UTC python3 -m unittest discover -s vendor/leftoff/tests
```

## License

MIT. See [LICENSE](LICENSE). leftoff's license is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

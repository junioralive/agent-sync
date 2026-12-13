<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-wordmark-dark.svg">
    <img src="assets/logo-wordmark-light.svg" alt="agent-sync" height="56">
  </picture>
</h1>

Keep your **Codex** and **Claude Code** chats in sync, both ways, on your own computer. Works on macOS and Windows.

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
| New messages | Added to the end of the same Claude chat, also after you continued it in Claude | Added to the same Codex chat. If someone replied inside Codex's copy, Codex gets a fresh, complete copy and the old one is archived (see [Limits](#limits)) |
| How fast | Within about 2–4 minutes | Within about 2–4 minutes |
| Chat titles and folders | Kept | Kept |
| Tool calls | Shown as readable `[Codex tool: …]` blocks | Converted by Codex |

Optional extras, off unless you turn them on:

- **New chats in the Claude sidebar:** add chats that appear from now on to the Claude desktop
  sidebar by themselves (`--auto-sidebar`). The Claude window opens each new chat once, about
  3 seconds each, and only while the Claude app is open.
- **Skills:** share skills between `~/.claude/skills` and `~/.agents/skills` (read by Codex), as links.
- **Instructions:** mirror your global `~/.claude/CLAUDE.md` into `~/.codex/AGENTS.md` and the
  other way, inside clearly marked blocks.

## Requirements

- macOS, or Windows 10 or 11
- Python 3.10 or newer. Python 3.14 or newer is recommended: it reads Codex's compressed chats by
  itself. With an older Python, also install `zstd` (`brew install zstd` on a Mac).
- Claude Code and Codex, each opened at least once
- For Claude Code → Codex: the `codex` command (`npm i -g @openai/codex`)

In this README, `~` means your home folder: `/Users/<you>` on a Mac, `C:\Users\<you>` on Windows.

## Install

### Mac

1. Open Terminal and run:

   ```bash
   git clone https://github.com/junioralive/agent-sync.git ~/agent-sync
   cd ~/agent-sync
   ./install.sh
   ```

2. Open the dashboard to check that your chats appear in both columns:

   ```bash
   agent-sync dashboard
   ```

### Windows

> Windows support is new. It is built to match the Mac version but has not yet been tested on
> many Windows PCs. If something does not work, please open an issue.

1. Install [Python](https://www.python.org/downloads/) (tick "Add python.exe to PATH" in the
   installer) and [Git](https://git-scm.com/download/win). Without Git, use **Code → Download ZIP**
   on GitHub and unzip it to `C:\Users\<you>\agent-sync`.
2. Open Command Prompt or PowerShell and run:

   ```bat
   git clone https://github.com/junioralive/agent-sync.git %USERPROFILE%\agent-sync
   cd %USERPROFILE%\agent-sync
   install.cmd
   ```

   In PowerShell, use `$HOME\agent-sync` in place of `%USERPROFILE%\agent-sync`, and `.\install.cmd`.
3. Open a **new** terminal window (so it picks up the `agent-sync` command) and run:

   ```bat
   agent-sync dashboard
   ```

No administrator rights are needed. Everything is installed for your Windows user only.

### Options

The first sync starts right away. With many chats it can take a few minutes; after that, each
sync takes about a second.

Add any of these options to `./install.sh` (Mac) or `install.cmd` (Windows). You can run the
installer again later to change them:

| Option | What it does |
|---|---|
| `--auto-sidebar` | Add new chats to the Claude desktop sidebar by themselves |
| `--with-skills` | Share skills between Claude Code and Codex |
| `--with-instructions` | Mirror `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` |
| `--no-schedule` | No background sync every 2 minutes |
| `--no-hook` | No sync when a Claude Code session starts or replies |

### What the installer adds

| | Mac | Windows |
|---|---|---|
| The `agent-sync` command | `~/.local/bin/agent-sync` | `~/.local/bin/agent-sync.cmd`, and that folder added to your PATH |
| Sync every 2 minutes | launchd job `local.agent-sync` | Task Scheduler task `agent-sync`, runs without a window |
| Sync when a Claude Code session starts and after each reply | Hooks in `~/.claude/settings.json` (backed up first) | Same |
| Settings | `~/.config/agent-sync/config.json` | Same |

A sync with nothing to do takes well under a second.

### Update

Mac:

```bash
cd ~/agent-sync
git pull
./install.sh
```

Windows:

```bat
cd %USERPROFILE%\agent-sync
git pull
install.cmd
```

The installer only changes what it owns and keeps your settings.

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

Two columns, Codex and Claude Code, grouped by project folder like the apps' sidebars. Every
chat card says the same things on both sides:

- **Synced** (both apps have every message) or **Syncing soon** (new messages, on their way)
- **Last message in Codex / Claude**, with the time
- **In sidebar**, or an **Add to sidebar** button, for that column's app

Drag a chat or a whole folder onto the other column to add it to that app's sidebar, or tick
several and use the bar at the bottom. Filters show chats not synced yet, chats missing from
either sidebar, and chats started in Codex or in Claude. **Activity** shows what each sync did,
in plain sentences.

It runs on `127.0.0.1` only. Every action needs a random token kept in agent-sync's state
folder, and requests from other web addresses are refused, so websites cannot trigger it. App icons are
read from the apps installed on your Mac (on Windows, a coloured dot is shown); agent-sync ships no logos.

### The Claude desktop sidebar

The Claude desktop app lists only the chats it has opened or imported. agent-sync's chats are
always available to Claude Code (`claude --resume`), and you add them to the sidebar from the
dashboard, with `agent-sync import-folder`, or automatically for new chats (`--auto-sidebar`).
All of them use the app's own `claude://resume` link, so the Claude window opens each chat once as
it is added. In Codex, every synced chat is in the sidebar unless you archived it; Add to sidebar
restores it.

## Safety

- **Original chats are never deleted or rewritten.** agent-sync only writes the copies it made and
  adds messages to the end of a chat.
- **Open chats are left alone.** A chat open in Claude (desktop or CLI) is never written; its
  new messages wait for the next sync after it closes.
- **No duplicates or loops.** Copies are recognised by content and by each app's records:
  an unused copy is never sent back, and a chat Codex imported from Claude comes back only with
  the turns written inside Codex.
- **Superseded copies are kept.** When an older duplicate copy is replaced, it is moved to
  `~/.local/state/agent-sync/superseded` (Claude) or archived (Codex), not deleted.
- **Settings are backed up** (`*.agent-sync.bak`) before agent-sync first changes them.
- **Nothing leaves your computer.** No telemetry, no accounts, no tokens copied between the apps.

## Limits

- **Codex keeps its original.** When you continue a Codex chat in Claude, Codex gets a second
  chat named "… · continued in Claude". Codex offers no way for another tool to add messages to
  its original chat, so agent-sync does not try.
- **Codex takes no more updates for a copy someone replied in.** That is Codex's rule. Once the
  replies written in Codex have reached the Claude chat, agent-sync gives Codex a fresh copy of the
  whole conversation and archives the old copy (archived chats can be restored in Codex). To do
  this it removes that one chat's entry from Codex's import list
  (`~/.codex/external_agent_session_imports.json`), after saving a backup of the list in
  `~/.local/state/agent-sync/codex-ledger-backups`.
- **Open chats wait.** A chat open in Claude is not written while it is open, so Codex's new
  messages reach it right after you close it or switch chats.
- **Very long Codex chats** keep their most recent 400,000 characters in Claude. The rest stays in Codex.
- **Windows support is new** and has had less testing than the Mac version. Linux is not supported yet.

## Uninstall

Mac:

```bash
cd ~/agent-sync
./uninstall.sh
```

Windows:

```bat
cd %USERPROFILE%\agent-sync
uninstall.cmd
```

This stops the background sync and removes the `agent-sync` command, the Claude Code hooks, the
mirrored instruction blocks and the skill links. On Windows it also takes the command's folder off
your PATH if the installer added it. Your chats stay as they are, in both apps, including every
copy agent-sync made. agent-sync's settings and state are kept, so installing again picks up where
it left off.

To also delete agent-sync's settings and state, add `--purge` (`./uninstall.sh --purge` or
`uninstall.cmd --purge`). This deletes the folders `~/.config/agent-sync` and
`~/.local/state/agent-sync`, which include the backups of Codex's import list and any duplicate
copies agent-sync set aside.

Then you can delete the `agent-sync` folder itself.

## How it works

- `bin/agent-sync`: the command and the sync logic.
- `vendor/leftoff`: [leftoff](https://github.com/ostiums/leftoff) by Vladimir Berestnev (MIT),
  which writes Codex chats as Claude Code sessions. agent-sync's changes are listed in
  [`vendor/leftoff/PATCHES.md`](vendor/leftoff/PATCHES.md).
- `lib/codex_rpc.py`: a small client for `codex app-server`, used for Codex's importer.
- `lib/oscompat.py`: the few things that differ between macOS and Windows.
- `install.sh` / `uninstall.sh` (Mac) and `install.cmd` / `uninstall.cmd` with `lib/install_windows.py` (Windows).
- `lib/dashboard`: the dashboard, using only the Python standard library.

Run the tests:

```bash
python3 -m unittest discover -s tests
TZ=UTC python3 -m unittest discover -s vendor/leftoff/tests
```

## License

MIT. See [LICENSE](LICENSE). leftoff's license is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

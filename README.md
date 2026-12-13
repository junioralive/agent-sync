<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-wordmark-dark.svg">
  <img src="assets/logo-wordmark-light.svg" alt="agent-sync" height="64">
</picture>

<h3>Your Codex and Claude Code chats, in sync. Both ways. On your own computer.</h3>

<p>
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows-F07A2E?style=flat-square" alt="Platform: macOS and Windows">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/telemetry-none-2EA043?style=flat-square" alt="No telemetry">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-555555?style=flat-square" alt="MIT license"></a>
</p>

<p>
  <a href="https://junioralive.github.io/agent-sync/"><b>Website</b></a> ·
  <a href="https://junioralive.github.io/agent-sync/demo/"><b>Live demo</b></a> ·
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#features"><b>Features</b></a> ·
  <a href="#how-it-works"><b>How it works</b></a> ·
  <a href="#the-dashboard"><b>Dashboard</b></a> ·
  <a href="#safety"><b>Safety</b></a> ·
  <a href="#faq"><b>FAQ</b></a>
</p>

<br>

<a href="https://junioralive.github.io/agent-sync/demo/"><img src="assets/dashboard.png" alt="The agent-sync dashboard: Codex and Claude Code side by side, grouped by project, with sync and sidebar status for every chat" width="100%"></a>
<sub>The dashboard, shown with made-up chats. <a href="https://junioralive.github.io/agent-sync/demo/">Try the live demo</a>.</sub>

</div>

<br>

Start a task in **Codex**, continue it in **Claude Code**, and go back again without losing a
message. agent-sync copies every Codex chat into Claude Code as a real Claude chat with its full
history, and every Claude Code chat into Codex. When either side gets new messages, they are added
to the same chat on the other side, within minutes.

Everything runs on your machine. agent-sync has no accounts, no telemetry, makes no network
requests of its own and stores no passwords or keys.

It works with the **Codex app and Codex CLI** from OpenAI, and the **Claude Code CLI and the
Claude desktop app** from Anthropic. Use it to move a conversation from Codex to Claude Code (or
back), keep one chat history across both coding agents, or switch tools when one hits a usage
limit, without starting over.

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="assets/icons/two-way.svg" width="24" height="24" alt=""><br>
      <b>Two-way sync</b><br>
      Codex chats become native Claude Code sessions, history included. Claude Code chats go
      into Codex through Codex's own importer.
    </td>
    <td width="50%" valign="top">
      <img src="assets/icons/fast.svg" width="24" height="24" alt=""><br>
      <b>Within minutes</b><br>
      Syncs every 2 minutes in the background and right after each Claude reply. A sync with
      nothing to do takes under a second.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="assets/icons/safe.svg" width="24" height="24" alt=""><br>
      <b>Safe by design</b><br>
      Original chats are never deleted or rewritten. Chats open in Claude are left alone.
      Settings are backed up before the first change.
    </td>
    <td valign="top">
      <img src="assets/icons/sidebar.svg" width="24" height="24" alt=""><br>
      <b>Both sidebars</b><br>
      See which chats each app lists, and add the rest with one click or by dragging. New
      chats can be added to the Claude sidebar automatically.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="assets/icons/columns.svg" width="24" height="24" alt=""><br>
      <b>A clear dashboard</b><br>
      Both apps side by side, grouped by project, with the status of every chat and a log of
      what each sync did, in plain sentences.
    </td>
    <td valign="top">
      <img src="assets/icons/local.svg" width="24" height="24" alt=""><br>
      <b>Stays on your computer</b><br>
      Reads and writes the chat files both apps already keep on disk. No cloud service in
      between.
    </td>
  </tr>
</table>

## Quick start

### Requirements

| Requirement | Details |
|---|---|
| **System** | macOS, or Windows 10 / 11 |
| **Python** | 3.10 or newer. 3.14+ recommended: it reads Codex's compressed chats by itself (with an older Python, also install `zstd`) |
| **Apps** | Claude Code and Codex, each opened at least once |
| **For Claude → Codex** | The `codex` command: `npm i -g @openai/codex` |

### macOS

```bash
git clone https://github.com/junioralive/agent-sync.git ~/agent-sync
cd ~/agent-sync
./install.sh
```

Then open the dashboard and check that your chats appear in both columns:

```bash
agent-sync dashboard
```

### Windows

> [!NOTE]
> Windows support is new. It mirrors the macOS version but has had less real-world testing.
> If something does not work, please [open an issue](https://github.com/junioralive/agent-sync/issues).

1. Install [Python](https://www.python.org/downloads/) (tick **Add python.exe to PATH**) and
   [Git](https://git-scm.com/download/win). No Git? Use **Code → Download ZIP** above and unzip
   it to `C:\Users\<you>\agent-sync`.
2. In Command Prompt:

   ```bat
   git clone https://github.com/junioralive/agent-sync.git %USERPROFILE%\agent-sync
   cd %USERPROFILE%\agent-sync
   install.cmd
   ```

   In PowerShell, write `$HOME\agent-sync` and `.\install.cmd` instead.
3. Open a **new** terminal window, so it finds the `agent-sync` command, and run
   `agent-sync dashboard`.

No administrator rights are needed: everything is installed for your Windows user only.

> [!TIP]
> The first sync starts right away. With many chats it can take a few minutes; after that each
> sync takes about a second.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-it-works-dark.svg">
  <img src="assets/how-it-works-light.svg" alt="Codex and Claude Code on either side of agent-sync, with chats flowing both ways" width="100%">
</picture>

| | Codex → Claude Code | Claude Code → Codex |
|---|---|---|
| **How** | Writes each chat as a native Claude Code session in `~/.claude/projects` | Uses Codex's own importer (the `codex app-server` API) |
| **New messages** | Added to the end of the same Claude chat, also after you continued it in Claude | Added to the same Codex chat. If someone replied inside Codex's copy, Codex gets a fresh, complete copy and the old one is archived |
| **Speed** | About 2–4 minutes | About 2–4 minutes |
| **Titles and folders** | Kept | Kept |
| **Tool calls** | Shown as readable `[Codex tool: …]` blocks | Converted by Codex |

`~` is your home folder: `/Users/<you>` on macOS, `C:\Users\<you>` on Windows.

## The dashboard

```bash
agent-sync dashboard
```

Two columns, **Codex** and **Claude Code**, grouped by project folder like the apps' own sidebars.
Every chat shows the same three things on both sides:

| Shows | Meaning |
|---|---|
| **Sync status** | *Synced* (both apps have every message) or *Syncing soon* (new messages on their way) |
| **Last message** | Which app the newest message was written in, and when |
| **Sidebar** | *In sidebar*, or an *Add to sidebar* button for that column's app |

Drag a chat or a whole folder onto the other column, or tick several and use the bar at the
bottom. Filters show chats that are not synced yet, chats missing from either sidebar, and chats
started in either app. **Activity** lists what each sync did.

The dashboard listens on `127.0.0.1` only. Every action needs a random token, and requests from
other web addresses are refused, so websites cannot trigger it.

<details>
<summary><b>Why the Claude window opens when chats are added to its sidebar</b></summary>
<br>

The Claude desktop app lists only chats it has opened or imported. agent-sync's chats are always
available to Claude Code (`claude --resume`); to put them in the desktop sidebar, agent-sync uses
the app's own `claude://resume` link, so the window opens each chat once, about 3 seconds each.
In Codex, every synced chat is in the sidebar unless you archived it; *Add to sidebar* restores it.

</details>

## Commands

| Command | What it does |
|---|---|
| `agent-sync dashboard` | Open the dashboard in your browser |
| `agent-sync sync` | Sync now |
| `agent-sync status` | Show what is synced and what is waiting |
| `agent-sync list <word>` | Find chats and their ids |
| `agent-sync import-folder <folder>` | Add every chat of one project folder to the Claude sidebar |
| `agent-sync open-claude <id>` | Open a chat in the Claude desktop app |
| `agent-sync open-codex <id>` | Open a chat in the Codex app |
| `agent-sync config` | Show the settings |

## Configuration

Add any of these to `./install.sh` (macOS) or `install.cmd` (Windows). Run the installer again
at any time to change them; it keeps everything else.

| Option | Effect |
|---|---|
| `--auto-sidebar` | Add new chats to the Claude desktop sidebar by themselves, while the Claude app is open |
| `--with-skills` | Share skills between `~/.claude/skills` and `~/.agents/skills` (read by Codex), as links |
| `--with-instructions` | Mirror `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`, inside clearly marked blocks |
| `--no-schedule` | No background sync every 2 minutes |
| `--no-hook` | No sync when a Claude Code session starts or replies |

<details>
<summary><b>What the installer adds</b></summary>
<br>

| | macOS | Windows |
|---|---|---|
| The `agent-sync` command | `~/.local/bin/agent-sync` | `~/.local/bin/agent-sync.cmd`, with that folder added to your PATH |
| Sync every 2 minutes | launchd job `local.agent-sync` | Task Scheduler task `agent-sync`, without a window |
| Sync when a session starts and after each reply | Claude Code hooks in `~/.claude/settings.json`, backed up first | Same |
| Settings | `~/.config/agent-sync/config.json` | Same |
| Logs and state | `~/.local/state/agent-sync` | Same |

</details>

## Safety

- **Originals are never deleted or rewritten.** agent-sync writes only the copies it made, and
  only adds messages to the end of a chat.
- **Open chats are left alone.** A chat open in Claude (desktop or CLI) is never written while it
  is open; its new messages arrive at the next sync after it closes.
- **No duplicates, no loops.** Copies are recognised by content and by each app's own records.
- **Nothing is thrown away.** Replaced copies are moved to `~/.local/state/agent-sync/superseded`
  (Claude) or archived (Codex). Codex's import list is backed up before agent-sync changes it.
- **Settings are backed up** (`*.agent-sync.bak`) before the first change.
- **Nothing leaves your computer.** No telemetry, no accounts, no tokens copied between the apps.

## Limitations

- **Codex keeps its original.** When you continue a Codex chat in Claude, Codex shows a second
  chat named "… · continued in Claude". Codex lets no other tool add messages to its original chat.
- **Codex takes no more updates for a copy someone replied in.** Once those replies have reached
  the Claude chat, agent-sync gives Codex a fresh copy of the whole conversation and archives the
  old one, which you can restore in Codex.
- **Very long Codex chats** keep their most recent 400,000 characters in Claude; the rest stays in Codex.
- **Linux** is not supported yet.

## FAQ

<details>
<summary><b>Can I move a Codex conversation to Claude Code, or a Claude Code chat to Codex?</b></summary>
<br>

Yes, that is what agent-sync does. Every Codex chat appears in Claude Code with its full history,
and every Claude Code chat appears in Codex. You do not export or paste anything: keep working in
whichever app you like, and new messages follow you to the other one.

</details>

<details>
<summary><b>Does agent-sync send my chats anywhere?</b></summary>
<br>

No. It reads and writes files on your computer and talks only to the `codex` command running on
your computer. The dashboard is served on `127.0.0.1` and is not reachable from other devices.

</details>

<details>
<summary><b>Does it work with the CLIs and IDE extensions, not just the desktop apps?</b></summary>
<br>

Yes. Claude Code and Codex keep the same chat files whichever way you use them, and agent-sync
works on those files.

</details>

<details>
<summary><b>Codex suddenly shows a new copy of one of my chats. Why?</b></summary>
<br>

Codex stops taking updates for a copy once someone replies inside it. When the Claude chat then
moves on, agent-sync gives Codex a fresh, complete copy and archives the old one, so Codex never
falls behind. Nothing is deleted: the old copy is in Codex's archived chats.

</details>

<details>
<summary><b>How do I see what agent-sync did?</b></summary>
<br>

Open **Activity** in the dashboard, run `agent-sync status`, or read the log at
`~/.local/state/agent-sync/agent-sync.log`.

</details>

<details>
<summary><b>Is this an official Anthropic or OpenAI tool?</b></summary>
<br>

No. agent-sync is an independent project, not made by, affiliated with or endorsed by Anthropic
or OpenAI. It reads the chat files both apps keep on disk, and those formats can change with an
app update.

</details>

## Update and uninstall

| | macOS | Windows |
|---|---|---|
| **Update** | `cd ~/agent-sync && git pull && ./install.sh` | `cd %USERPROFILE%\agent-sync && git pull && install.cmd` |
| **Uninstall** | `cd ~/agent-sync && ./uninstall.sh` | `cd %USERPROFILE%\agent-sync && uninstall.cmd` |

Uninstalling stops the background sync and removes the command, the Claude Code hooks, the
mirrored instruction blocks and the skill links (and, on Windows, the PATH entry the installer
added). **Your chats stay as they are, in both apps.** Settings and state are kept, so installing
again picks up where it left off.

> [!WARNING]
> `--purge` (`./uninstall.sh --purge` or `uninstall.cmd --purge`) also deletes
> `~/.config/agent-sync` and `~/.local/state/agent-sync`, including the backups of Codex's import
> list and any copies agent-sync set aside.

Afterwards you can delete the `agent-sync` folder itself.

## Development

| Path | Purpose |
|---|---|
| `bin/agent-sync` | The command and the sync logic |
| `lib/dashboard` | The dashboard, using only the Python standard library |
| `lib/codex_rpc.py` | A small client for `codex app-server`, used for Codex's importer |
| `lib/oscompat.py` | The few things that differ between macOS and Windows |
| `install.sh`, `uninstall.sh` | Installer for macOS |
| `install.cmd`, `uninstall.cmd`, `lib/install_windows.py` | Installer for Windows |
| `docs/`, `tools/build_site.py` | The website and live demo (GitHub Pages); rebuild with `python3 tools/build_site.py` |
| `vendor/leftoff` | [leftoff](https://github.com/ostiums/leftoff), which writes Codex chats as Claude Code sessions; changes listed in [`PATCHES.md`](vendor/leftoff/PATCHES.md) |

Run the tests:

```bash
python3 -m unittest discover -s tests
TZ=UTC python3 -m unittest discover -s vendor/leftoff/tests
```

## Credits and license

agent-sync is released under the [MIT license](LICENSE). It includes
[leftoff](https://github.com/ostiums/leftoff) by Vladimir Berestnev, also MIT; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

<sub>Not affiliated with Anthropic or OpenAI. Claude and Claude Code are trademarks of Anthropic; Codex and ChatGPT are trademarks of OpenAI.</sub>

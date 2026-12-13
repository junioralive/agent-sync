# Changes to leftoff in agent-sync

Upstream: https://github.com/ostiums/leftoff at the commit in `UPSTREAM_COMMIT`. License: `LICENSE` (MIT).
Changed places are marked `agent-sync patch` in `leftoff.py`.

1. **Compressed rollouts.** Codex stores most rollouts as `.jsonl.zst`. They are read with
   `compression.zstd` (Python 3.14+) or the `zstd` command.
2. **Paginated threads.** Codex splits long threads over several rollout files
   (`rollout-<ts>-<thread>_<page>.jsonl`). Pages are stitched together in order and duplicate
   records (by `ordinal`) are dropped; only the newest page is listed per thread.
3. **Smaller in-memory records.** Bookkeeping records (token counts, world state, base
   instructions, compaction) are dropped while reading, and very long tool output is shortened.
4. **"Continued in Claude" counts conversation turns, not lines.** The Claude desktop app adds
   bookkeeping lines when it imports a session; those no longer make a copy look continued.
5. **One chat instead of new copies.** When a Codex chat gets new messages after its Claude copy
   was continued in Claude, the new messages are added to the end of that same Claude chat
   (state `mode: append`, `mirrored`: how many Codex items it already holds) instead of a new
   session. The same goes for Codex's copy of a Claude chat that is continued inside Codex: its
   own turns are added to the original Claude chat. Earlier extra copies are moved to the
   superseded folder (`LEFTOFF_SUPERSEDED_DIR`).
6. **Open chats are never written.** A session a Claude process has open (`--resume=<id>` or
   `--session-id <id>`) is skipped and retried at the next sync, for both rewrites and appends.

7. **Replaced Codex copies stay recognised.** When agent-sync gives Codex a fresh copy of a chat,
   it removes the old copy from Codex's import list and keeps that record in a file of its own
   (`LEFTOFF_EXTRA_ORIGIN`). leftoff reads both, so the old copy is never mistaken for a new
   Codex chat and copied into Claude a second time.

8. **Open chats are detected on Windows too.** Upstream skips the check there; this version reads
   the running processes' command lines with PowerShell, so a chat open in Claude is never written.

Tests for the changed behaviour are in `tests/test_leftoff.py`; 11 upstream tests were updated
from "a new session" to "the same session". Only `leftoff.py` is vendored, so the upstream tests of
leftoff's own installer and Claude plugin packaging (`InstallerTests`, `PluginTests`) are left out.

"""Tests for agent-sync's own logic (leftoff has its own tests in vendor/leftoff/tests)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory()
os.environ.update(AGENT_SYNC_STATE_DIR=f"{TMP.name}/state", AGENT_SYNC_CONFIG=f"{TMP.name}/config.json",
                  CLAUDE_CONFIG_DIR=f"{TMP.name}/claude", CODEX_HOME=f"{TMP.name}/codex")
Path(TMP.name, "config.json").write_text(json.dumps({"skip_skills": ["caveman*"]}))


def load(name, path):
    loader = SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


T = load("agent_sync_cli", ROOT / "bin" / "agent-sync")


def write_session(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


def user(text, **kw):
    return {"type": "user", "message": {"role": "user", "content": text}, "timestamp": "2026-12-01T10:00:00Z", **kw}


def assistant(text, model="claude-opus-5-5"):
    return {"type": "assistant", "timestamp": "2026-12-01T10:00:01Z",
            "message": {"role": "assistant", "model": model, "content": [{"type": "text", "text": text}]}}


class ConfigTests(unittest.TestCase):
    def test_defaults_keep_optional_features_off(self):
        self.assertFalse(T.CONFIG["skills"])
        self.assertFalse(T.CONFIG["instructions"])

    def test_skip_patterns(self):
        self.assertTrue(T._skip_skill("caveman-commit"))
        self.assertTrue(T._skip_skill(".system"))
        self.assertFalse(T._skip_skill("swiftui"))


class CopyDetectionTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(TMP.name) / "claude/projects/-w"

    def test_untouched_copy_of_a_codex_chat_is_not_sent_back(self):
        p = write_session(self.dir / "a.jsonl", [user("[This chat was moved from Codex (…)]\n\nq"),
                                                 assistant("answer", model="<synthetic>")])
        self.assertTrue(T._is_unused_copy(p, None))

    def test_copy_continued_in_claude_is_sent(self):
        p = write_session(self.dir / "b.jsonl", [user("[This chat was moved from Codex (…)]\n\nq"),
                                                 assistant("answer", model="<synthetic>"),
                                                 user("next"), assistant("a real reply")])
        self.assertFalse(T._is_unused_copy(p, 3))

    def test_desktop_bookkeeping_lines_do_not_count_as_use(self):
        p = write_session(self.dir / "c.jsonl", [user("[This chat was moved from Codex (…)]\n\nq"),
                                                 assistant("answer", model="<synthetic>"),
                                                 {"type": "mode", "mode": "normal"}, {"type": "custom-title", "customTitle": "x"}])
        self.assertTrue(T._is_unused_copy(p, 2))

    def test_native_claude_chat_is_sent(self):
        p = write_session(self.dir / "d.jsonl", [user("hello"), assistant("hi")])
        self.assertFalse(T._is_unused_copy(p, None))


class CodexBehindTests(unittest.TestCase):
    """A Codex copy with its own replies only counts as stuck if Claude has turns Codex lacks."""
    def setUp(self):
        self.dir = Path(TMP.name) / "claude/projects/-behind"
        self.rec = {"imported_at": 1796119200}  # 2026-12-01T10:00:00Z, when the helper messages were written

    def test_only_turns_that_came_from_codex(self):
        synced = {**user("[Continued in Codex …]"), "timestamp": "2026-12-02T10:00:00Z", "agentSync": {}}
        p = write_session(self.dir / "a.jsonl", [user("old"), synced])
        self.assertFalse(T.codex_is_behind(p, self.rec))

    def test_new_turn_written_in_claude(self):
        p = write_session(self.dir / "b.jsonl", [user("old"), {**user("new"), "timestamp": "2026-12-02T10:00:00Z"}])
        self.assertTrue(T.codex_is_behind(p, self.rec))


class TitleTests(unittest.TestCase):
    def test_chat_that_started_in_codex(self):
        self.assertEqual(T.codex_title("⬡ ChatGPT: Weather app"), "Weather app · continued in Claude")
        self.assertEqual(T.codex_title("⬡ Codex: Fix it"), "Fix it · continued in Claude")

    def test_chat_that_started_in_claude(self):
        self.assertEqual(T.codex_title("Plan the release"), "Plan the release")


class InstructionBlockTests(unittest.TestCase):
    def test_blocks_from_before_the_rename_are_replaced(self):
        p = Path(TMP.name) / "AGENTS.md"
        p.write_text("own text\n\n<!-- tandem:begin (mirrored from x) -->\nold\n<!-- tandem:end -->\n")
        T._put_block(p, "src", "new body", dry_run=False)
        text = p.read_text()
        self.assertIn("own text", text)
        self.assertIn("<!-- agent-sync:begin", text)
        self.assertNotIn("tandem", text)
        self.assertNotIn("old", text)
        self.assertEqual(text.count("new body"), 1)

    def test_writing_twice_changes_nothing(self):
        p = Path(TMP.name) / "CLAUDE.md"
        p.write_text("mine\n")
        T._put_block(p, "src", "body", dry_run=False)
        first = p.read_text()
        self.assertFalse(T._put_block(p, "src", "body", dry_run=False))
        self.assertEqual(p.read_text(), first)


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D = load("agent_sync_dashboard", ROOT / "lib" / "dashboard" / "server.py")

    def test_activity_is_plain_sentences_and_skips_quiet_runs(self):
        lines = ["2026-12-13 13:37:50 to-claude: Imported: 3, unchanged: 234 (rc=0)",
                 "2026-12-13 13:52:51 to-claude: Imported: 0, unchanged: 251 (rc=0)",
                 "2026-12-13 13:52:52 to-codex: imported 1, failed 0",
                 "2026-12-13 13:52:53 skills: 0 new link(s)"]
        events, last = self.D.friendly_log(lines, {})
        self.assertEqual([e["text"] for e in events], ["Sent 1 chat to Codex", "Updated 3 chats from Codex in Claude"])
        self.assertEqual(last, "13:52")

    def test_actions_need_the_token_and_a_local_host(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(("127.0.0.1", 0), self.D.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def status(path, headers=None, data=None):
            req = urllib.request.Request(base + path, data=data, headers=headers or {})
            try:
                return urllib.request.urlopen(req, timeout=5).status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(status("/api/sync", data=b"{}"), 403)
            self.assertEqual(status("/api/sync", {"X-Agent-Sync-Token": "wrong"}, b"{}"), 403)
            self.assertEqual(status("/", {"Host": "evil.example"}), 403)
            self.assertEqual(status("/"), 200)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()

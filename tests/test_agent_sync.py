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


class FreshCopyTests(unittest.TestCase):
    """Codex gets a fresh copy only after every reply written in Codex reached the Claude chat."""
    def setUp(self):
        self.rollout = Path(TMP.name) / "codex/sessions/2026/12/01/rollout-2026-12-01T10-00-00-abc-thread.jsonl"
        self.rollout.parent.mkdir(parents=True, exist_ok=True)
        self.rollout.write_text('{"type":"turn_context"}\n')

    def record(self, stamp):
        T.LEFTOFF_STATE.parent.mkdir(parents=True, exist_ok=True)
        T.LEFTOFF_STATE.write_text(json.dumps({"__sources__": {str(self.rollout): stamp}}))

    def test_replies_already_in_claude(self):
        st = self.rollout.stat()
        self.record([st.st_mtime_ns, st.st_size])
        self.assertTrue(T.codex_twin_mirrored("abc-thread"))

    def test_new_reply_not_copied_yet(self):
        st = self.rollout.stat()
        self.record([st.st_mtime_ns, st.st_size])
        with self.rollout.open("a") as f:
            f.write('{"type":"response_item"}\n')
        self.assertFalse(T.codex_twin_mirrored("abc-thread"))

    def test_never_copied(self):
        self.record([])
        T.LEFTOFF_STATE.write_text(json.dumps({"__sources__": {}}))
        self.assertFalse(T.codex_twin_mirrored("abc-thread"))


class SkippedUpdateTests(unittest.TestCase):
    """When Codex quietly ignores an update to its copy, the next sync makes a fresh copy."""
    def setUp(self):
        self.chat = write_session(T.CLAUDE / "projects/-skipped/skipped-chat.jsonl", [user("hello"), assistant("hi")])
        os.utime(self.chat, (1000, 1000))
        T.LEDGER.parent.mkdir(parents=True, exist_ok=True)
        self.record = {"source_path": str(self.chat), "imported_thread_id": "thread-1",
                       "source_modified_at": 1, "imported_at": 0, "content_sha256": "x"}
        T.LEDGER.write_text(json.dumps({"records": [self.record]}))
        T.SKIPPED.unlink(missing_ok=True)

    def tearDown(self):
        self.chat.unlink(missing_ok=True)
        T.LEDGER.unlink(missing_ok=True)
        T.SKIPPED.unlink(missing_ok=True)

    def mine(self):
        picked, why = T.claude_candidates()
        return [p for p in picked if p["path"] == str(self.chat)], why

    def test_ignored_update_leads_to_a_fresh_copy(self):
        picked, _ = self.mine()
        self.assertEqual(len(picked), 1)
        self.assertNotIn("refresh", picked[0])
        T.note_skipped_updates(picked, set(), "[]", {str(self.chat): self.record})
        picked, why = self.mine()
        self.assertEqual(picked[0].get("refresh"), "thread-1")
        self.assertEqual(why["fresh_copy"], 1)

    def test_refused_fresh_copy_waits_until_the_chat_changes(self):
        T.note_skipped_updates(self.mine()[0], set(), "[]", {str(self.chat): self.record})
        T.note_skipped_updates(self.mine()[0], set(), "[]", {})
        picked, why = self.mine()
        self.assertEqual(picked, [])
        self.assertEqual(why["codex_refused"], 1)
        os.utime(self.chat, (2000, 2000))
        self.assertEqual(self.mine()[0][0].get("refresh"), "thread-1")

    def test_success_or_reported_failure_clears_the_mark(self):
        T.note_skipped_updates(self.mine()[0], set(), "[]", {str(self.chat): self.record})
        T.note_skipped_updates(self.mine()[0], {str(self.chat)}, "[]", {})
        self.assertEqual(self.mine()[0][0].get("refresh"), None)

    def test_new_chats_are_not_marked(self):
        T.note_skipped_updates(self.mine()[0], set(), "[]", {})
        self.assertEqual(T.read_json(T.SKIPPED), {})


class ArchiveLaterTests(unittest.TestCase):
    """A replaced Codex copy that is open in Codex is archived by a later sync."""
    def run_archive(self, rc, out=""):
        from unittest import mock
        res = T.subprocess.CompletedProcess([], rc, out, "")
        with mock.patch.object(T, "codex_rpc", return_value=res):
            return T.archive_codex_copy("old-thread")

    def test_open_copy_is_retried_until_archived(self):
        T.ARCHIVE_LATER.unlink(missing_ok=True)
        self.assertFalse(self.run_archive(1, "thread old-thread already has an active writer"))
        self.assertIn("old-thread", T.read_json(T.ARCHIVE_LATER))
        self.assertTrue(self.run_archive(0))
        self.assertEqual(T.read_json(T.ARCHIVE_LATER), {})

    def test_already_archived_counts_as_done(self):
        self.assertTrue(self.run_archive(1, "no rollout found for thread id old-thread"))


class AutoSidebarTests(unittest.TestCase):
    """New chats go into the Claude sidebar; chats that existed when the setting was turned on do not."""
    def setUp(self):
        self.dir = Path(TMP.name) / "claude/projects/-sidebar"
        T.SIDEBAR_STATE.unlink(missing_ok=True)

    def run_sync(self):
        from unittest import mock
        opened = []
        with mock.patch.object(T, "_claude_app_running", return_value=True), \
                mock.patch.object(T, "_in_desktop", return_value=False), \
                mock.patch.object(T.time, "sleep"), \
                mock.patch.object(T._leftoff(), "_session_is_open", return_value=False), \
                mock.patch.object(T.subprocess, "run", side_effect=lambda a, **k: opened.append(a[1])):
            T.auto_sidebar(dry_run=False)
        return opened

    def test_existing_chats_are_left_alone_and_new_ones_added(self):
        old = write_session(self.dir / "old-chat.jsonl", [user("hello"), assistant("hi")])
        os.utime(old, (1, 1))
        self.assertEqual(self.run_sync(), [])  # first run only records what exists
        new = write_session(self.dir / "new-chat.jsonl", [user("next"), assistant("ok")])
        os.utime(new, (1, 1))
        self.assertEqual(self.run_sync(), ["claude://resume?session=new-chat"])
        self.assertEqual(self.run_sync(), [])  # added once only


class RpcClientTests(unittest.TestCase):
    def test_a_quiet_server_cannot_hang_the_reader(self):
        R = load("codex_rpc", ROOT / "lib" / "codex_rpc.py")
        import subprocess, time as _t
        p = subprocess.Popen(["sleep", "5"], stdout=subprocess.PIPE)
        try:
            start = _t.time()
            self.assertIsNone(R.Lines(p.stdout).read(_t.time() + 0.3))
            self.assertLess(_t.time() - start, 2)
        finally:
            p.kill(); p.wait(); p.stdout.close()


class WindowsInstallerTests(unittest.TestCase):
    """The parts of the Windows installer that do not need Windows itself."""
    def setUp(self):
        self.W = load("install_windows", ROOT / "lib" / "install_windows.py")
        self.dir = Path(tempfile.mkdtemp(dir=TMP.name))

    def test_hooks_added_once_and_removed_with_other_hooks_kept(self):
        settings = self.dir / "settings.json"
        mine = {"type": "command", "command": "other-tool"}
        settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [mine]}]}, "model": "x"}))
        cmd = '"C:/Python314/pythonw.exe" "C:/Users/a/agent-sync/bin/agent-sync" sync --quiet'
        self.W.add_hooks(settings, cmd)
        self.W.add_hooks(settings, cmd)  # installing again does not add a second entry
        s = json.loads(settings.read_text())
        self.assertEqual(sum(h["command"] == cmd for g in s["hooks"]["Stop"] for h in g["hooks"]), 1)
        self.assertEqual(len(s["hooks"]["SessionStart"]), 1)
        self.assertTrue((self.dir / "settings.json.agent-sync.bak").exists())
        self.W.remove_hooks(settings)
        s = json.loads(settings.read_text())
        self.assertEqual(s["hooks"], {"Stop": [{"hooks": [mine]}]})
        self.assertEqual(s["model"], "x")

    def test_path_entry_added_once_and_removed(self):
        folder = Path("C:/Users/a/.local/bin")
        added = self.W.path_with("C:/Windows;C:/Tools", folder)
        self.assertTrue(added.endswith(str(folder)))
        self.assertIsNone(self.W.path_with(added, folder))
        self.assertEqual(self.W.path_without(added, folder), "C:/Windows;C:/Tools")
        self.assertIsNone(self.W.path_without("C:/Windows", folder))

    def test_task_runs_every_two_minutes_without_window_and_on_battery(self):
        from datetime import datetime
        import xml.etree.ElementTree as ET
        xml = self.W.task_xml(Path("C:/Py/pythonw.exe"), Path("C:/a & b/bin/agent-sync"), Path("C:/a & b"),
                              "PC\\me", datetime(2026, 12, 13, 10, 0))
        ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
        root = ET.fromstring(xml.split("?>", 1)[1])  # also proves the XML is well formed
        self.assertEqual(root.find(".//t:Interval", ns).text, "PT2M")
        self.assertEqual(root.find(".//t:Command", ns).text, "C:/Py/pythonw.exe")
        self.assertEqual(root.find(".//t:Arguments", ns).text, '"C:/a & b/bin/agent-sync" sync --quiet')
        self.assertEqual(root.find(".//t:DisallowStartIfOnBatteries", ns).text, "false")
        self.assertEqual(root.find(".//t:MultipleInstancesPolicy", ns).text, "IgnoreNew")

    def test_config_keeps_existing_choices(self):
        cfg = self.dir / "config.json"
        cfg.write_text(json.dumps({"skills": True, "skip_skills": ["x*"]}))
        out = self.W.write_config(cfg, skills=False, instructions=False, auto_sidebar=True)
        self.assertEqual((out["skills"], out["auto_sidebar"], out["skip_skills"]), (True, True, ["x*"]))

    def test_shim_runs_the_script_with_all_arguments(self):
        shim = self.dir / "agent-sync.cmd"
        self.W.write_shim(shim, Path("C:/Py/python.exe"), Path("C:/a/bin/agent-sync"))
        text = shim.read_bytes().decode()
        self.assertIn('"C:/Py/python.exe" "C:/a/bin/agent-sync" %*', text)
        self.assertIn("\r\n", text)
        self.assertIn("agent-sync launcher", text)  # how uninstall recognises its own file


class OsCompatTests(unittest.TestCase):
    def setUp(self):
        self.O = load("oscompat_t", ROOT / "lib" / "oscompat.py")

    def test_claude_app_folder_per_system(self):
        from unittest import mock
        home = Path("/home/me")
        with mock.patch.object(self.O, "WINDOWS", True), mock.patch.dict(os.environ, {"APPDATA": "C:/Users/me/AppData/Roaming"}):
            self.assertEqual(self.O.claude_app_dir(home), Path("C:/Users/me/AppData/Roaming/Claude"))
        with mock.patch.object(self.O, "WINDOWS", False), mock.patch.object(self.O, "MAC", True):
            self.assertEqual(self.O.claude_app_dir(home), home / "Library/Application Support/Claude")

    def test_lock_is_exclusive(self):
        f1 = open(Path(TMP.name) / "t.lock", "a")
        f2 = open(Path(TMP.name) / "t.lock", "a")
        try:
            self.assertTrue(self.O.try_lock(f1))
            import subprocess
            code = "import sys; sys.path.insert(0, sys.argv[1]); import oscompat; f=open(sys.argv[2],'a'); sys.exit(0 if oscompat.try_lock(f) else 3)"
            r = subprocess.run([sys.executable, "-c", code, str(ROOT / "lib"), str(Path(TMP.name) / "t.lock")])
            self.assertEqual(r.returncode, 3)  # a second process cannot take it
        finally:
            f1.close(); f2.close()

    def test_windows_tab_list_is_read(self):
        from unittest import mock
        out = "\nClaude.exe                   4242 Console    1    210,000 K\n"
        with mock.patch.object(self.O, "WINDOWS", True), \
                mock.patch.object(self.O.subprocess, "run", return_value=mock.Mock(stdout=out)):
            self.assertTrue(self.O.app_running("Claude"))
        with mock.patch.object(self.O, "WINDOWS", True), \
                mock.patch.object(self.O.subprocess, "run", return_value=mock.Mock(stdout="INFO: No tasks are running")):
            self.assertFalse(self.O.app_running("Claude"))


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

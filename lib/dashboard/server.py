#!/usr/bin/env python3
"""agent-sync dashboard: a local web page to see and move chats between Codex and Claude Code.

Listens on 127.0.0.1 only. Every state-changing request must carry the per-run token that is
embedded in the page, and the Host header must be the local address, so other websites
cannot trigger actions (CSRF / DNS rebinding).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
_loader = SourceFileLoader("agent_sync_cli", str(ROOT / "bin" / "agent-sync"))
_spec = importlib.util.spec_from_loader("agent_sync_cli", _loader)
AS = importlib.util.module_from_spec(_spec)
_loader.exec_module(AS)

HOME = Path.home()
CLAUDE, CODEX = AS.CLAUDE, AS.CODEX
DESKTOP_SESSIONS = AS.OS.claude_app_dir(HOME) / "claude-code-sessions"


def _load_token():
    """One token per user, kept across restarts, so a page left open keeps working."""
    path = AS.STATE_DIR / "dashboard-token"
    try:
        token = path.read_text().strip()
        if len(token) >= 32:
            return token
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)
    return token


TOKEN = _load_token()
PORT = int(os.environ.get("AGENT_SYNC_PORT", "8765"))
PY = sys.executable or "python3"

TS_RE = re.compile(rb'"timestamp":"([^"]+)"')
APP_NAME = "agent-sync"
ICON_DIR = AS.STATE_DIR / "icons"
APP_BUNDLES = {"claude": ["/Applications/Claude.app"],
               "codex": ["/Applications/Codex.app", "/Applications/ChatGPT.app"]}


def app_icon(which: str) -> bytes | None:
    """The app's own icon, read from the installed app (no logos ship with this tool)."""
    import plistlib
    if not AS.OS.MAC:
        return None  # elsewhere the dashboard shows a coloured dot instead
    out = ICON_DIR / f"{which}.png"
    for bundle in APP_BUNDLES.get(which, []):
        b = Path(bundle)
        if not b.is_dir():
            continue
        try:
            if not out.exists() or out.stat().st_mtime < b.stat().st_mtime:
                info = plistlib.loads((b / "Contents/Info.plist").read_bytes())
                name = info.get("CFBundleIconFile") or "AppIcon"
                icns = b / "Contents/Resources" / (name if name.endswith(".icns") else name + ".icns")
                ICON_DIR.mkdir(parents=True, exist_ok=True)
                subprocess.run(["sips", "-s", "format", "png", "-Z", "96", str(icns), "--out", str(out)],
                               capture_output=True, timeout=20)
            return out.read_bytes() if out.exists() else None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
    return None


def friendly_log(lines: list[str], titles: dict[str, str]) -> list[dict]:
    """Turn the sync log into short sentences, newest first, quiet runs folded together."""
    out = []
    for raw in lines:
        m = re.match(r"(\d{4}-\d\d-\d\d) (\d\d:\d\d):\d\d (.*)", raw)
        if not m:
            continue
        day, hhmm, msg = m.groups()
        text, kind = None, "info"
        if (r := re.match(r"to-claude: Imported: (\d+)", msg)):
            n = int(r.group(1))
            text, kind = (f"Updated {n} chat{'s' if n != 1 else ''} from Codex in Claude", "claude") if n else (None, "")
        elif (r := re.match(r"to-codex: imported (\d+), failed (\d+)", msg)):
            n, f = int(r.group(1)), int(r.group(2))
            text, kind = (f"Sent {n} chat{'s' if n != 1 else ''} to Codex" + (f", {f} failed" if f else ""), "codex")
        elif (r := re.match(r"(?:dashboard: )?(?:desktop import|added to Claude sidebar): ([0-9a-f-]{36})", msg)):
            text, kind = f"Added “{titles.get(r.group(1), 'a chat')}” to the Claude sidebar", "claude"
        elif (r := re.match(r"skills: (\d+) new", msg)) and int(r.group(1)):
            text = f"Shared {r.group(1)} new skill{'s' if r.group(1) != '1' else ''}"
        elif msg.startswith(("dashboard: sent to Codex: ", "dashboard: error", "dashboard: failed")):
            text, kind = msg.split(": ", 1)[1].capitalize(), "codex"
        elif (r := re.match(r"to-codex: fresh copy of ([0-9a-f-]{36})", msg)):
            text, kind = f"Gave Codex an up-to-date copy of “{titles.get(r.group(1), 'a chat')}”; the old one is archived", "codex"
        elif re.match(r"to-claude: .*rc=[1-9]", msg) or "no completion event" in msg:
            text, kind = "A sync step did not finish; it will retry", "warn"
        if text:
            out.append({"day": day, "time": hhmm, "text": text, "kind": kind})
    last = next((m.group(1) for raw in reversed(lines)
                 if (m := re.match(r"\d{4}-\d\d-\d\d (\d\d:\d\d)", raw)) and "to-claude:" in raw), None)
    return list(reversed(out))[:40], last



# ------------------------------------------------------------------ inventory
_summary_cache: dict[str, tuple[tuple[int, int], dict]] = {}


def _summarize(path: Path) -> dict:
    st = path.stat()
    key = (st.st_mtime_ns, st.st_size)
    hit = _summary_cache.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    title = first_user = cwd = moved = None
    last = ""
    last_marked = False        # the newest message was added by agent-sync (from Codex)
    reply_synthetic = False    # the newest reply was not written by a Claude model
    msgs = 0
    with open(path, "rb") as f:
        for raw in f:
            if b'"custom-title"' in raw or b'"ai-title"' in raw:
                try:
                    rec = json.loads(raw)
                    title = rec.get("customTitle") or rec.get("aiTitle") or title
                except ValueError:
                    pass
                continue
            is_msg = b'"type":"user"' in raw or b'"type":"assistant"' in raw \
                or b'"type": "user"' in raw or b'"type": "assistant"' in raw
            if cwd is None and b'"cwd"' in raw:
                try:
                    cwd = json.loads(raw).get("cwd")
                except ValueError:
                    pass
            if is_msg:
                msgs += 1
                m = TS_RE.search(raw) or re.search(rb'"timestamp": "([^"]+)"', raw)
                if m and m.group(1).decode() >= last:
                    last = m.group(1).decode()
                    last_marked = b'"agentSync"' in raw or b'"tandem"' in raw
                if b'"type":"assistant"' in raw or b'"type": "assistant"' in raw:
                    reply_synthetic = b'"model":"<synthetic>"' in raw or b'"model": "<synthetic>"' in raw
                if first_user is None and (b'"type":"user"' in raw or b'"type": "user"' in raw):
                    try:
                        rec = json.loads(raw)
                        c = (rec.get("message") or {}).get("content")
                        text = c if isinstance(c, str) else next(
                            (b.get("text") for b in c or [] if isinstance(b, dict) and b.get("type") == "text"), None)
                        if text and not rec.get("isMeta") and moved is None:
                            moved = text.startswith(AS.MOVED_PREFIX)
                        if text and not text.startswith(("<", "[")) and not rec.get("isMeta"):
                            first_user = text.strip().splitlines()[0][:90]
                    except ValueError:
                        pass
    if not last:
        last = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(st.st_mtime))
    out = {"title": title or first_user or "(untitled)", "cwd": cwd or str(HOME), "last": last, "messages": msgs,
           "moved": bool(moved), "lastMarked": last_marked, "replySynthetic": reply_synthetic, "mtime_ns": st.st_mtime_ns, "mtime": st.st_mtime}
    _summary_cache[str(path)] = (key, out)
    return out


def _desktop_index() -> dict[str, dict]:
    """cliSessionId -> {localId, title} for the account the desktop app is signed in to now."""
    best, best_t = None, -1.0
    for d in DESKTOP_SESSIONS.glob("*/*"):
        for f in d.glob("local_*.json"):
            t = f.stat().st_mtime
            if t > best_t:
                best, best_t = d, t
    out = {}
    if best is None:
        return out
    for f in best.glob("local_*.json"):
        try:
            rec = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if rec.get("cliSessionId") and not rec.get("isArchived"):
            out[rec["cliSessionId"]] = {"localId": rec.get("sessionId"), "title": rec.get("title")}
    return out


PREFIXES = (("⬡ ChatGPT: ", "ChatGPT Work"), ("⬡ Codex: ", "Codex"))
UUID_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


def _codex_archived() -> set[str]:
    """Codex threads moved out of the Codex sidebar (archived). Codex keeps them in archived_sessions."""
    out = set()
    for f in (CODEX / "archived_sessions").glob("rollout-*.jsonl*"):
        if (m := UUID_RE.findall(f.name)):
            out.add(m[-1])
    return out


def inventory() -> dict:
    st = AS.read_json(AS.LEFTOFF_STATE)
    copies = {v["session_id"]: cid for cid, v in st.items()
              if cid != "__sources__" and isinstance(v, dict) and v.get("session_id")}
    ledger = {r.get("source_path"): r for r in AS.read_json(AS.LEDGER).get("records", []) if isinstance(r, dict)}
    desktop = _desktop_index()
    archived = _codex_archived()
    items = []
    for path in (CLAUDE / "projects").glob("*/*.jsonl"):
        try:
            meta = _summarize(path)
        except OSError:
            continue
        if meta["messages"] == 0:
            continue
        sid = path.stem
        title = meta["title"]
        dk = desktop.get(sid)
        entry = st.get(copies.get(sid, ""), {}) if sid in copies else {}
        if sid in copies and meta["moved"]:
            origin, source, codex_id = "codex", "Codex", copies[sid]
            for pre, label in PREFIXES:
                if title.startswith(pre):
                    title, source = title[len(pre):], label
        else:
            origin, source = "claude", "Claude"
            codex_id = (ledger.get(str(path)) or {}).get("imported_thread_id")
            if dk and dk.get("title"):
                title = dk["title"]
            for pre, _label in PREFIXES:
                if title.startswith(pre):
                    title, source = title[len(pre):], "Continued from Codex"
        started = "codex" if origin == "codex" or source == "Continued from Codex" else "claude"
        # Messages agent-sync added carry its marker. In a chat copied from Codex, Codex's replies are
        # written as <synthetic>; in a Claude chat that model only marks Claude Code's own notices.
        from_codex = meta["lastMarked"] or (origin == "codex" and meta["replySynthetic"])
        last_in = "codex" if from_codex else "claude"
        rec = ledger.get(str(path)) or {}
        replied = bool(origin == "claude" and codex_id and AS.codex_is_behind(path, rec) and _twin_replied(codex_id))
        if origin == "codex":
            status = "synced"
        elif not codex_id:
            status = "pending" if time.time() - meta["mtime"] < AS.QUIET_MINUTES * 60 else "claudeOnly"
        elif replied:
            status = "pending"  # the next sync gives Codex a fresh, complete copy
        elif int(rec.get("source_modified_at") or 0) != meta["mtime_ns"] and AS.codex_is_behind(path, rec):
            status = "pending"
        else:
            status = "synced"
        items.append({
            "id": sid, "path": str(path), "title": title, "source": source, "origin": origin,
            "startedIn": started, "lastIn": last_in, "status": status,
            "cwd": meta["cwd"], "folder": Path(meta["cwd"]).name or "~", "last": meta["last"],
            "codexId": codex_id, "inCodex": bool(codex_id), "inClaude": True,
            "inDesktop": bool(dk), "desktopId": dk["localId"] if dk else None,
            "inCodexSidebar": bool(codex_id) and codex_id not in archived,
            "continued": origin == "claude" or entry.get("mode") == "append",
            "codexReplied": replied,
        })
    items.sort(key=lambda i: i["last"], reverse=True)
    log_tail = AS.LOG.read_text(encoding="utf-8").splitlines()[-400:] if AS.LOG.exists() else []
    events, last_sync = friendly_log(log_tail, {i["id"]: i["title"] for i in items})
    return {"items": items, "events": events, "lastSync": last_sync, "appName": APP_NAME,
            "generatedAt": time.time()}


_twin_cache: dict[str, tuple[float, bool]] = {}


def _twin_replied(thread_id: str) -> bool:
    hit = _twin_cache.get(thread_id)
    if hit and time.time() - hit[0] < 120:
        return hit[1]
    val = AS.codex_twin_has_own_turns(thread_id)
    _twin_cache[thread_id] = (time.time(), val)
    return val


# ------------------------------------------------------------------ jobs
JOBS: dict[str, dict] = {}
JOB_LOCK = threading.Lock()


def _job(kind: str, total: int) -> dict:
    job = {"id": uuid.uuid4().hex[:8], "kind": kind, "status": "running", "done": 0, "total": total,
           "lines": [], "started": time.time()}
    with JOB_LOCK:
        JOBS[job["id"]] = job
    return job


def _say(job: dict, line: str) -> None:
    job["lines"].append(line)
    AS.log(f"dashboard: {line}")


def _run(job: dict, fn) -> None:
    def target():
        try:
            fn()
            job["status"] = "done"
        except Exception as exc:  # report, never crash the server
            job["status"] = "failed"
            _say(job, f"error: {exc}")
    threading.Thread(target=target, daemon=True).start()


def job_sync(dry: bool) -> dict:
    job = _job("sync", 1)

    def work():
        args = [PY, str(ROOT / "bin" / "agent-sync"), "sync"] + (["--dry-run"] if dry else [])
        r = subprocess.run(args, capture_output=True, text=True)
        for ln in (r.stdout + r.stderr).splitlines():
            job["lines"].append(ln)
        job["done"] = 1
    _run(job, work)
    return job


def job_to_desktop(ids: list[str], dry: bool) -> dict:
    job = _job("to-desktop", len(ids))

    def work():
        for sid in ids:
            if not re.fullmatch(r"[0-9a-f-]{36}", sid):
                _say(job, f"skipped invalid id {sid!r}")
            elif sid in _desktop_index():
                _say(job, f"already in sidebar: {sid}")
            elif dry:
                _say(job, f"would add to Claude sidebar: {sid}")
            else:
                AS.OS.open_url(f"claude://resume?session={sid}")
                time.sleep(3)
                ok = sid in _desktop_index()
                _say(job, f"{'added to Claude sidebar' if ok else 'sent to Claude sidebar'}: {sid}")
            job["done"] += 1
    _run(job, work)
    return job


def _rpc(method: str, params: dict, spawn: bool = False, timeout: str = "60") -> subprocess.CompletedProcess:
    env = dict(os.environ, RPC_TIMEOUT=timeout, RPC_DRAIN="900" if spawn else "5")
    return subprocess.run([PY, str(AS.RPC)] + (["--spawn"] if spawn else []) + [method, json.dumps(params)],
                          capture_output=True, text=True, env=env, cwd=AS.OS.TMP)


def job_to_codex(ids: list[str], dry: bool) -> dict:
    """Put chats in the Codex sidebar: import the ones Codex does not have, unarchive archived ones."""
    inv = {i["id"]: i for i in inventory()["items"]}
    new = [inv[s] for s in ids if s in inv and not inv[s]["codexId"]]
    hidden = [inv[s] for s in ids if s in inv and inv[s]["codexId"] and not inv[s]["inCodexSidebar"]]
    job = _job("to-codex", len(new) + len(hidden))

    def work():
        for s in ids:
            if s not in inv:
                _say(job, f"unknown chat {s}")
            elif inv[s]["inCodexSidebar"]:
                _say(job, f"already in the Codex sidebar: {inv[s]['title']}")
        if dry:
            for p in new + hidden:
                _say(job, f"would add to the Codex sidebar: {p['title']}")
            job["done"] = len(new) + len(hidden)
            return
        for p in hidden:
            r = _rpc("thread/unarchive", {"threadId": p["codexId"]})
            if r.returncode != 0:  # Codex app not running: ask a fresh app-server instead
                r = _rpc("thread/unarchive", {"threadId": p["codexId"]}, spawn=True)
            _say(job, f"{'added to the Codex sidebar' if r.returncode == 0 else 'could not unarchive'}: {p['title']}")
            job["done"] += 1
        if not new:
            return
        sessions = [{"path": p["path"], "cwd": p["cwd"] if os.path.isdir(p["cwd"]) else str(HOME),
                     "title": AS.codex_title(p["title"])} for p in new]
        params = {"migrationItems": [{"itemType": "SESSIONS", "description": "agent-sync dashboard",
                                      "cwd": None, "details": {"sessions": sessions}}], "source": "agent-sync"}
        r = _rpc("externalAgentConfig/import", params, spawn=True, timeout="1800")
        done = [ln for ln in r.stderr.splitlines() if "import/completed" in ln]
        if not done:
            _say(job, f"Codex import gave no result (rc={r.returncode})")
            return
        res = json.loads(done[-1])["params"]["itemTypeResults"][0]
        for s in res["successes"]:
            _say(job, f"sent to Codex: {s.get('title')}")
        for f in res["failures"]:
            _say(job, f"failed: {json.dumps(f)[:200]}")
        job["done"] += len(new)
    _run(job, work)
    return job


def open_in(target: str, sid: str) -> str:
    inv = {i["id"]: i for i in inventory()["items"]}
    item = inv.get(sid)
    if not item:
        raise ValueError("unknown chat")
    if target == "claude":
        url = (f"claude://claude.ai/epitaxy/{item['desktopId']}" if item["desktopId"]
               else f"claude://resume?session={sid}")
    else:
        if not item["codexId"]:
            raise ValueError("this chat is not in Codex yet")
        url = f"codex://threads/{item['codexId']}"
    AS.OS.open_url(url)
    return url


# ------------------------------------------------------------------ http
class Handler(BaseHTTPRequestHandler):
    server_version = "agent-sync"

    def log_message(self, *a):  # keep the terminal quiet
        pass

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        if self.path in ("/", "/index.html"):
            html = (HERE / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN) \
                .replace("__APP_NAME__", APP_NAME)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            return self.wfile.write(html.encode())
        if self.path == "/logo.svg":
            return self._send(200, (ROOT / "assets" / "logo-mark.svg").read_bytes(), "image/svg+xml")
        if self.path in ("/icon/claude.png", "/icon/codex.png"):
            data = app_icon(self.path.split("/")[-1][:-4])
            if data is None:
                return self._send(404, b"no icon", "text/plain")
            return self._send(200, data, "image/png")
        if self.path == "/api/state":
            return self._json(inventory())
        if self.path.startswith("/api/jobs"):
            with JOB_LOCK:
                jobs = sorted(JOBS.values(), key=lambda j: j["started"], reverse=True)[:10]
            return self._json({"jobs": jobs})
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._host_ok() or not secrets.compare_digest(self.headers.get("X-Agent-Sync-Token", ""), TOKEN):
            return self._send(403, b"forbidden", "text/plain")
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
            body = json.loads(self.rfile.read(n) or b"{}")
            dry = bool(body.get("dryRun"))
            ids = [str(x) for x in body.get("ids", [])][:500]
            if self.path == "/api/sync":
                return self._json(job_sync(dry))
            if self.path == "/api/to-desktop":
                return self._json(job_to_desktop(ids, dry))
            if self.path == "/api/to-codex":
                return self._json(job_to_codex(ids, dry))
            if self.path == "/api/open":
                return self._json({"opened": open_in(body.get("target"), str(body.get("id")))})
        except ValueError as exc:
            return self._json({"error": str(exc)}, 400)
        self._send(404, b"not found", "text/plain")


def _running_dashboard(port: int) -> bool:
    """True if an agent-sync dashboard already answers on this port."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return b'name="app" content="agent-sync-dashboard"' in r.read(4096)
    except OSError:
        return False


def main() -> None:
    srv = None
    for port in range(PORT, PORT + 10):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            if _running_dashboard(port):
                url = f"http://127.0.0.1:{port}/"
                print(f"agent-sync dashboard is already running: {url}", flush=True)
                if "--open" in sys.argv:
                    AS.OS.open_url(url)
                return
    if srv is None:
        sys.exit(f"agent-sync dashboard: ports {PORT}-{PORT + 9} are all in use; set AGENT_SYNC_PORT")
    url = f"http://127.0.0.1:{port}/"
    print(f"agent-sync dashboard: {url}  (Ctrl+C to stop)", flush=True)
    if "--open" in sys.argv:
        AS.OS.open_url(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

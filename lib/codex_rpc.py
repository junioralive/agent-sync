#!/usr/bin/env python3
"""Minimal JSON-RPC client for the Codex app-server (newline-delimited JSON over stdio).

Usage: codex_rpc.py [--spawn] METHOD [PARAMS_JSON]
Default connects to the running app-server daemon via `codex app-server proxy`
(same state the Codex desktop app uses). --spawn starts a private app-server instead.
Prints the result JSON; notifications go to stderr.

Environment: RPC_TIMEOUT (seconds to wait for the answer, default 1800) and RPC_DRAIN (seconds to
keep reading notifications after it, e.g. for import/completed). Every wait has a deadline.
"""
import json, os, select, shutil, subprocess, sys, time


class Lines:
    """Read lines from a pipe with a deadline, so a quiet server can never hang the caller."""

    def __init__(self, stream):
        self.fd, self.buf = stream.fileno(), b""
        self.queue = None
        if os.name == "nt":  # select() works only on sockets there: read on a helper thread instead
            import queue, threading
            self.queue = queue.Queue()

            def pump():
                for line in iter(stream.readline, b""):
                    if line.strip():  # an empty string means the end of output
                        self.queue.put(line.rstrip(b"\r\n").decode("utf-8", "replace"))
                self.queue.put("")
            threading.Thread(target=pump, daemon=True).start()

    def read(self, deadline):
        if self.queue is not None:
            import queue
            try:
                return self.queue.get(timeout=max(0.0, deadline - time.time()))
            except queue.Empty:
                return None
        while b"\n" not in self.buf:
            left = deadline - time.time()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.fd], [], [], left)
            if not ready:
                return None
            chunk = os.read(self.fd, 65536)
            if not chunk:
                if self.buf:
                    line, self.buf = self.buf, b""
                    return line.decode("utf-8", "replace")
                return ""
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", "replace")


def main():
    args = sys.argv[1:]
    spawn = False
    if args and args[0] == "--spawn":
        spawn, args = True, args[1:]
    method = args[0]
    params = json.loads(args[1]) if len(args) > 1 else {}
    codex = os.environ.get("CODEX_BIN") or shutil.which("codex") or os.path.expanduser("~/.local/bin/codex")
    cmd = [codex, "app-server"] + ([] if spawn else ["proxy"])
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = Lines(p.stdout)

    def send(obj):
        p.stdin.write((json.dumps(obj) + "\n").encode()); p.stdin.flush()

    def note(line):
        print(line if "externalAgentConfig" in line else line[:2000], file=sys.stderr)

    def wait(id_, timeout):
        deadline = time.time() + timeout
        while True:
            line = out.read(deadline)
            if line is None:
                p.kill()
                raise SystemExit("timeout waiting for " + method)
            if line == "":
                raise SystemExit("app-server closed: " + p.stderr.read().decode("utf-8", "replace")[-2000:])
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == id_ and ("result" in msg or "error" in msg):
                return msg
            if "method" in msg:
                note(line.strip())

    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "agent-sync", "title": "agent-sync", "version": "0.1.0"}, "capabilities": {"experimentalApi": True}}})
        init = wait(1, 60)
        if "error" in init:
            raise SystemExit(json.dumps(init))
        send({"method": "initialized"})
        send({"id": 2, "method": method, "params": params})
        res = wait(2, float(os.environ.get("RPC_TIMEOUT", "1800")))
        # Keep reading notifications briefly (e.g. import/completed), never past the deadline.
        if os.environ.get("RPC_DRAIN"):
            deadline = time.time() + float(os.environ["RPC_DRAIN"])
            while True:
                line = out.read(deadline)
                if not line:
                    break
                note(line.strip())
                if "import/completed" in line:
                    break
        print(json.dumps(res.get("result", res), indent=1))
        if "error" in res:
            sys.exit(1)
    finally:
        try:
            p.stdin.close()
        except OSError:
            pass
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()


if __name__ == "__main__":
    main()

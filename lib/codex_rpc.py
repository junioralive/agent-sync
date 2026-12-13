#!/usr/bin/env python3
"""Minimal JSON-RPC client for the Codex app-server (newline-delimited JSON over stdio).

Usage: codex_rpc.py [--spawn] METHOD [PARAMS_JSON]
Default connects to the running app-server daemon via `codex app-server proxy`
(same state the Codex desktop app uses). --spawn starts a private app-server instead.
Prints the result JSON; notifications go to stderr.
"""
import json, os, shutil, subprocess, sys, time

def main():
    args = sys.argv[1:]
    spawn = False
    if args and args[0] == "--spawn":
        spawn, args = True, args[1:]
    method = args[0]
    params = json.loads(args[1]) if len(args) > 1 else {}
    codex = os.environ.get("CODEX_BIN") or shutil.which("codex") or os.path.expanduser("~/.local/bin/codex")
    cmd = [codex, "app-server"] + ([] if spawn else ["proxy"])
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    def send(obj):
        p.stdin.write(json.dumps(obj) + "\n"); p.stdin.flush()
    def wait(id_, timeout):
        end = time.time() + timeout
        while time.time() < end:
            line = p.stdout.readline()
            if not line:
                raise SystemExit("app-server closed: " + p.stderr.read()[-2000:])
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == id_ and ("result" in msg or "error" in msg):
                return msg
            if "method" in msg:
                print(json.dumps(msg) if "externalAgentConfig" in msg.get("method", "") else json.dumps(msg)[:2000], file=sys.stderr)
        raise SystemExit("timeout waiting for " + method)
    send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "agent-sync", "title": "agent-sync", "version": "0.1.0"}, "capabilities": {"experimentalApi": True}}})
    init = wait(1, 60)
    if "error" in init:
        raise SystemExit(json.dumps(init))
    send({"method": "initialized"})
    send({"id": 2, "method": method, "params": params})
    res = wait(2, float(os.environ.get("RPC_TIMEOUT", "1800")))
    # drain trailing notifications briefly (e.g. import/completed)
    if os.environ.get("RPC_DRAIN"):
        end = time.time() + float(os.environ["RPC_DRAIN"])
        while time.time() < end:
            line = p.stdout.readline()
            if not line: break
            print(line.strip() if "externalAgentConfig" in line else line.strip()[:2000], file=sys.stderr)
            if "import/completed" in line: break
    print(json.dumps(res.get("result", res), indent=1))
    p.stdin.close(); p.terminate()

if __name__ == "__main__":
    main()

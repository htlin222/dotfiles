#!/usr/bin/env python3
"""Call an agy-bridge MCP tool directly over stdio (no Claude Code MCP session needed).

Usage:
  agy_call.py [--timeout SEC] list
  agy_call.py [--timeout SEC] <tool> '<json-args>'     e.g. web_lookup '{"query":"..."}'
  agy_call.py [--timeout SEC] <tool> @args.json
AGY_* env vars pass through to the bridge. Prints the tool's text; the footer carries model + session id.
Exit: 0 ok, 1 tool error, 2 usage/protocol error, 124 timeout.
"""
import json, os, queue, signal, subprocess, sys, tempfile, threading, time

def main():
    argv = sys.argv[1:]
    timeout = 700.0
    if len(argv) >= 2 and argv[0] == "--timeout":
        timeout = float(argv[1]); argv = argv[2:]
    if not argv:
        print(__doc__); sys.exit(2)
    if argv[0] != "list":
        raw = argv[1] if len(argv) > 1 else "{}"
        if raw.startswith("@"):
            with open(raw[1:]) as fh: args = json.load(fh)
        else:
            args = json.loads(raw)

    errlog = tempfile.TemporaryFile(mode="w+")  # file, not PIPE: no stderr deadlock
    p = subprocess.Popen(["npx", "-y", "agy-bridge"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=errlog, text=True, bufsize=1, start_new_session=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(l) for l in p.stdout] + [lines.put(None)], daemon=True).start()
    deadline = time.time() + timeout

    def stderr_tail():
        errlog.seek(0); return errlog.read()[-2000:]

    def send(m):
        p.stdin.write(json.dumps(m) + "\n"); p.stdin.flush()

    def recv(i):
        while True:
            left = deadline - time.time()
            if left <= 0:
                print(f"[agy_call] timeout after {timeout:.0f}s", file=sys.stderr); sys.exit(124)
            try: line = lines.get(timeout=left)
            except queue.Empty: continue
            if line is None:
                print("bridge exited:\n" + stderr_tail(), file=sys.stderr); sys.exit(2)
            try: m = json.loads(line)
            except ValueError: continue
            if m.get("id") != i: continue
            if "error" in m:
                print(f"RPC error: {m['error']}", file=sys.stderr); sys.exit(2)
            return m["result"]

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "agy_call", "version": "2"}}})
        recv(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        if argv[0] == "list":
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            for t in recv(2)["tools"]:
                props = json.dumps(t["inputSchema"].get("properties", {}), ensure_ascii=False)
                print(f"## {t['name']}\n{t.get('description', '')}\nargs: {props}\n")
            return
        t0 = time.time()
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": argv[0], "arguments": args}})
        res = recv(3)
        for c in res.get("content", []):
            if c.get("type") == "text": print(c["text"])
        print(f"\n[agy_call] {time.time() - t0:.0f}s{' | isError' if res.get('isError') else ''}", file=sys.stderr)
        if res.get("isError"): sys.exit(1)
    finally:
        try: p.stdin.close()
        except Exception: pass
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGTERM)  # kill npx + node + agy children
            except ProcessLookupError: pass

if __name__ == "__main__":
    main()

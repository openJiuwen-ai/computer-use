# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

r"""End-to-end CUA task inside the isolated desktop.

Starts ``computer_use_mcp --desktop isolated``, opens the Tk fixture in
the child session, types text, and reads the editor back.  Run after the
one-time setup:

  .venv\Scripts\python.exe tests/manual/isolated_desktop_cua.py
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

TIMEOUT = int(os.environ.get("CUA_SMOKE_TIMEOUT", "120")) + 30
FIXTURE = Path(__file__).with_name("isolated_fixture.py")
CODE = f'''
import subprocess, sys, time
subprocess.Popen([sys.executable, {str(FIXTURE)!r}])
time.sleep(4)
print("APPS:", [a.display_name for a in computer.list_apps()])
app = computer.app(window_title="CUA Isolated Fixture")
obs = app.read(view="tree")
print("READ:", obs.text[:300])
print("TYPE:", app.type_text("Hello from the isolated desktop"))
time.sleep(1)
final = app.read(view="tree", full=True)
print("BACK:", final.text[:600])
'''
if os.environ.get("CUA_CUA_CODE_FILE"):
    CODE = Path(os.environ["CUA_CUA_CODE_FILE"]).read_text(encoding="utf-8")


def _say(message=""):
    sys.stdout.write(str(message) + "\n")


def _reader(stream, output):
    for line in iter(stream.readline, b""):
        output.put(line)
    output.put(None)


def _send(process, message):
    process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
    process.stdin.flush()


def _await(process, output, identifier, deadline):
    while time.monotonic() < deadline:
        try:
            line = output.get(timeout=max(0.1, deadline - time.monotonic()))
        except queue.Empty:
            break
        if line is None:
            break
        try:
            payload = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        if payload.get("id") == identifier:
            return payload
    raise TimeoutError(f"No MCP response for id {identifier}.")


def main():
    command = [
        sys.executable, "-m", "computer_use_mcp",
        "--desktop", "isolated",
        "--isolated-preview", "visible",
        "--isolated-timeout", os.environ.get("CUA_SMOKE_TIMEOUT", "120"),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    output = queue.Queue()
    threading.Thread(target=_reader, args=(process.stdout, output), daemon=True).start()
    deadline = time.monotonic() + TIMEOUT
    try:
        _send(process, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "isolated-cua", "version": "1"}},
        })
        initialized = _await(process, output, 1, deadline)
        _say(f"initialize: {initialized.get('result', {}).get('serverInfo')}")
        _send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        _send(process, {
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "computer_use",
                       "arguments": {"title": "isolated desktop CUA task", "code": CODE}},
        })
        result = _await(process, output, 2, deadline)
        payload = result.get("result", {})
        text = "\n".join(part.get("text", "") for part in payload.get("content", []) if isinstance(part, dict))
        _say(text[:3000])
        if payload.get("isError"):
            raise SystemExit("The isolated worker reported an error.")
        if "Hello from the isolated desktop" not in text:
            raise SystemExit("The isolated task did not read the typed text back.")
        _say("isolated desktop CUA task: OK")
    finally:
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(20)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(15)
        leftover = process.stderr.read().decode("utf-8", "replace").strip()
        if leftover:
            _say("server stderr:\n" + leftover[-2000:])


if __name__ == "__main__":
    main()

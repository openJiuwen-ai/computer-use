# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""End-to-end check for the Windows isolated desktop.

Run once after `computer-use-isolated setup`:

  .venv\\Scripts\\python.exe tests/manual/isolated_desktop_smoke.py

The script starts `computer_use_mcp --desktop isolated`, performs the MCP
handshake, lists running applications from inside the child session, and then
closes stdin.  The preview window is visible for inspection.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time

TIMEOUT = int(os.environ.get("CUA_SMOKE_TIMEOUT", "60")) + 30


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
        if payload.get("method") == "notifications/message":
            continue
    raise TimeoutError(f"No MCP response for id {identifier}.")


def _require_result(payload, *, what):
    if "error" in payload:
        raise SystemExit(f"{what} returned a JSON-RPC error: {payload['error']}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise SystemExit(f"{what} returned no result payload: {payload!r}")
    return result


def main():
    command = [
        sys.executable,
        "-m",
        "computer_use_mcp",
        "--desktop",
        "isolated",
        "--isolated-preview",
        "visible",
        "--isolated-timeout",
        os.environ.get("CUA_SMOKE_TIMEOUT", "60"),
    ]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    output = queue.Queue()
    reader = threading.Thread(target=_reader, args=(process.stdout, output), daemon=True)
    reader.start()
    deadline = time.monotonic() + TIMEOUT
    try:
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "isolated-smoke", "version": "1"},
                },
            },
        )
        initialized = _require_result(_await(process, output, 1, deadline), what="initialize")
        server = initialized.get("serverInfo", {})
        _say(f"initialize: {server.get('name')} {server.get('version')}")
        _send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "computer_use",
                    "arguments": {
                        "title": "isolated desktop smoke",
                        "code": "print([app.display_name for app in computer.list_apps()][:10])",
                    },
                },
            },
        )
        result = _require_result(_await(process, output, 2, deadline), what="tools/call")
        content = result.get("content", [])
        text = "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
        _say(text[:1000])
        if result.get("isError"):
            raise SystemExit("The isolated worker reported an error.")
        _say("isolated desktop: OK")
    finally:
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(15)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(15)
        leftover = process.stderr.read().decode("utf-8", "replace").strip()
        if leftover:
            _say("server stderr:\n" + leftover[-2000:])


if __name__ == "__main__":
    main()

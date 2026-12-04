"""Exercise real connector ownership on a configured Mac. Run with the app executable and B account."""

import argparse
import concurrent.futures
import json
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(executable, account):
    def command(*args, check=True):
        proc = subprocess.run([executable, *args], check=False, capture_output=True, text=True, timeout=45)
        if not check:
            return proc
        if proc.returncode:
            raise RuntimeError(proc.stderr)
        return json.loads(proc.stdout)

    def disconnect(connection_id):
        state = command("disconnect", connection_id)["state"]
        require(state == "disconnected", "Disconnect must return the disconnected state.")

    def stopped(pid):
        for _ in range(60):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(0.05)
        return False

    def descriptor_count(pid):
        proc = subprocess.run(
            ["/usr/sbin/lsof", "-a", "-nP", "-p", str(pid), "-iTCP:5900", "-sTCP:ESTABLISHED", "-Fn"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return sum(line.startswith("n") and line.endswith("->127.0.0.1:5900") for line in proc.stdout.splitlines())

    def start_then_crash_caller():
        caller = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import signal, subprocess, sys\nsubprocess.run(sys.argv[1:], check=True)\nsignal.pause()",
                executable,
                "connect",
                account,
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            if not select.select([caller.stdout], [], [], 45)[0]:
                raise TimeoutError("The caller did not receive a connection.")
            return json.loads(caller.stdout.readline())
        finally:
            caller.kill()
            caller.wait(timeout=5)
            caller.stdout.close()

    if command("status")["state"] != "disconnected":
        raise RuntimeError("This test requires an initially disconnected connector.")
    active = {}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: command("connect", account), range(4)))
        active = replies[0]
        require(
            active["state"] == "connected" and all(reply == active for reply in replies),
            "Expected concurrent clients to share one connected desktop.",
        )
        require(descriptor_count(active["pid"]) == 1, "Expected one established upstream connection.")
        first = active
        os.kill(first["pid"], signal.SIGKILL)
        require(stopped(first["pid"]), "The terminated owner is still present.")
        require(command("status")["state"] == "disconnected", "Status still reports the terminated owner.")
        active = start_then_crash_caller()
        require(command("status") == active, "The caller's exit changed the connection.")
        require(active["connectionID"] != first["connectionID"], "The replacement reused the previous ID.")
        require(descriptor_count(active["pid"]) == 1, "The replacement must own one upstream connection.")
        stale = command("disconnect", first["connectionID"], check=False)
        require(stale.returncode != 0 and command("status") == active, "A stale ID must leave the replacement active.")
        os.kill(active["pid"], signal.SIGSTOP)
        hung = command("status")
        require(
            hung["state"] == "unresponsive" and hung["connectionID"] == active["connectionID"],
            "Status must identify the unresponsive owner.",
        )
        disconnect(active["connectionID"])
        require(stopped(active["pid"]), "Disconnect returned before the unresponsive owner exited.")
        disconnect(active["connectionID"])
        active = command("connect", account)
        require(descriptor_count(active["pid"]) == 1, "Reconnect must establish one upstream connection.")
        disconnect(active["connectionID"])
        require(stopped(active["pid"]), "The last owner is still running.")
        require(command("status")["state"] == "disconnected", "The last connection is still active.")
        return {
            "concurrentClients": len(replies),
            "upstreamConnections": 1,
            "callerCrashSurvived": True,
            "forcedExitRecovery": True,
            "staleDisconnectRejected": True,
            "unresponsiveOwnerCleaned": True,
            "finalState": "disconnected",
        }
    finally:
        if active.get("connectionID"):
            command("disconnect", active["connectionID"], check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("account")
    options = parser.parse_args()
    json.dump(verify(options.executable.resolve(), options.account), sys.stdout, indent=2)

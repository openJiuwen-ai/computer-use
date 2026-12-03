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


def verify(executable, account):
    def command(*args, check=True):
        proc = subprocess.run([executable, *args], check=False, capture_output=True, text=True, timeout=45)
        if not check:
            return proc
        if proc.returncode:
            raise RuntimeError(proc.stderr)
        return json.loads(proc.stdout)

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
        assert all(reply == active for reply in replies) and active["state"] == "connected"
        assert descriptor_count(active["pid"]) == 1
        first = active
        os.kill(first["pid"], signal.SIGKILL)
        assert stopped(first["pid"]) and command("status")["state"] == "disconnected"
        active = start_then_crash_caller()
        assert command("status") == active
        assert active["connectionID"] != first["connectionID"] and descriptor_count(active["pid"]) == 1
        assert command("disconnect", first["connectionID"], check=False).returncode != 0
        assert command("status") == active
        os.kill(active["pid"], signal.SIGSTOP)
        hung = command("status")
        assert hung["state"] == "unresponsive" and hung["connectionID"] == active["connectionID"]
        assert command("disconnect", active["connectionID"])["state"] == "disconnected"
        assert stopped(active["pid"])
        assert command("disconnect", active["connectionID"])["state"] == "disconnected"
        active = command("connect", account)
        assert descriptor_count(active["pid"]) == 1
        assert command("disconnect", active["connectionID"])["state"] == "disconnected"
        assert stopped(active["pid"]) and command("status")["state"] == "disconnected"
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
        if active and not stopped(active["pid"]):
            os.kill(active["pid"], signal.SIGCONT)
            command("disconnect", active["connectionID"], check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("account")
    options = parser.parse_args()
    sys.stdout.write(json.dumps(verify(options.executable.resolve(), options.account), indent=2) + "\n")

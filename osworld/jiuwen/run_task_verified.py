#!/usr/bin/env python3
"""Run the openjiuwen cua agent on one OSWorld-Verified task.

Two processes, because the halves need different openjiuwen versions: this
one (Verified's .venv) owns DesktopEnv -- the task's setup, the VM image and
the grader, all OSWorld-Verified's own, unmodified -- and jiuwen/
openjiuwen_agent.py (.venv-cua) is the agent.

Run it from the checkout root (its docker provider keeps the VM image in
./docker_vm_data)::

    .venv/Scripts/python.exe jiuwen/run_task_verified.py --domain chrome --task-id <uuid>
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFIED_ROOT = os.environ.get("OSWORLD_VERIFIED_ROOT", REPO_ROOT)  # this copy lives inside the Verified checkout
sys.path[:0] = [VERIFIED_ROOT]

from dotenv import load_dotenv

load_dotenv(os.path.join(REPO_ROOT, ".env"))  # model + LLM-judge keys

from desktop_env.controllers import setup as verified_setup
from desktop_env.desktop_env import DesktopEnv
from jiuwen.cua_bridge.desktop import Guest
from jiuwen.ensure_guest_tools import ensure_guest_tools
from jiuwen.ensure_kvm import ensure_kvm
from jiuwen.run_common import CUA_PYTHON, run_agent_child, save_run_record
from jiuwen.run_switches import add_switches, proxy_problem
from jiuwen.verified_patches import slow_scripted_waits, tolerate_setup_tempdir_cleanup

tolerate_setup_tempdir_cleanup(verified_setup)
slow_scripted_waits(DesktopEnv, verified_setup.SetupController)

# jiuwen.tools.infeasible imports openjiuwen, which only .venv-cua has; its marker name is all we need.
INFEASIBLE_MARKER = "infeasible.json"
# Verified's docker image user password (DesktopEnv's own default for non-AWS providers).
VERIFIED_VM_PASSWORD = "password"


class AbortRun(Exception):
    """A run that cannot go on; main() prints the message to stderr and exits 1."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--eval-version", default="v1", choices=["v1"], help="Agent prompt flavour; always v1.")
    parser.add_argument("--boot-wait-seconds", type=float, default=60.0)
    parser.add_argument("--max-iterations", type=int, default=0, help="Agent step cap; 0 = unlimited.")
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--time-budget", type=float, default=0.0,
                        help="Agent wall-clock seconds before it is killed; 0 = no limit (default).")
    parser.add_argument("--autosave-every", type=int, default=6)
    parser.add_argument("--browser-agent", action="store_true",
                        help="Add the browser_agent subagent, attached to the VM's Chrome over CDP.")
    parser.add_argument("--completion-confirmation", action="store_true",
                        help="Review every completion claim (and declare_infeasible) before the run ends.")
    add_switches(parser)
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    if not os.path.isfile(CUA_PYTHON):
        raise AbortRun(f"{CUA_PYTHON} not found; create .venv-cua with agent-core-gh installed.")
    task_path = os.path.join(VERIFIED_ROOT, "evaluation_examples", "examples", args.domain, f"{args.task_id}.json")
    with open(task_path, encoding="utf-8") as f:
        example = json.load(f)
    instruction = example["instruction"]
    sys.stdout.write(f"Task {args.domain}/{args.task_id} (OSWorld-Verified): {instruction}\n")
    sys.stdout.flush()

    if not ensure_kvm():
        raise AbortRun("Aborting: /dev/kvm is not available to Docker.")
    # Verified's docker provider tests os.path.exists("/dev/kvm") on the HOST, which is never true on
    # Windows, so it runs QEMU without KVM (smoke 10-05: 4 min task -> 25 min). ensure_kvm() just
    # proved the Docker daemon has /dev/kvm; answer that one path accordingly, leave the checkout as is.
    _exists = os.path.exists

    def _exists_with_kvm(p):
        return True if p == "/dev/kvm" else _exists(p)

    os.path.exists = _exists_with_kvm
    # --proxy: tasks marked "proxy": true get the residential proxy from PROXY_CONFIG_FILE (tinyproxy in
    # the guest, Chrome started with --proxy-server); others run direct. Off, sites such as cars.com and
    # drugs.com refuse a datacenter IP (chrome 82279c77, b070486d).
    if args.proxy and proxy_problem(os.getcwd()):
        raise AbortRun(proxy_problem(os.getcwd()))
    env = DesktopEnv(provider_name="docker", headless=True, action_space="pyautogui",
                     client_password=VERIFIED_VM_PASSWORD, enable_proxy=args.proxy)
    try:
        sys.stdout.write(f"Container up. server_port={env.server_port}\n")
        sys.stdout.flush()
        sys.stdout.write(f"Watch it live at: http://localhost:{env.vnc_port}/vnc.html\n")
        sys.stdout.flush()
        await asyncio.to_thread(env.reset, task_config=example)
        sys.stdout.write(f"Waiting {args.boot_wait_seconds:.0f}s for the guest desktop to settle...\n")
        sys.stdout.flush()
        time.sleep(args.boot_wait_seconds)
        # The Verified image lacks xdotool, which non-ASCII type_text runs on.
        still_missing = await asyncio.to_thread(ensure_guest_tools, Guest(f"http://localhost:{env.server_port}"),
                                                VERIFIED_VM_PASSWORD)
        if still_missing:
            raise AbortRun(f"Aborting: guest is missing {', '.join(still_missing)} after install; "
                           "the cua tools cannot act without them.")

        results_dir = os.path.join(REPO_ROOT, "results", "cua_bridge", args.run_name or args.task_id)
        os.makedirs(results_dir, exist_ok=True)
        marker = os.path.join(results_dir, INFEASIBLE_MARKER)
        if os.path.exists(marker):
            os.remove(marker)
        started = time.monotonic()
        # The agent's sudo note reads OSWORLD_CLIENT_PASSWORD: the Verified image's password.
        status = await asyncio.to_thread(run_agent_child, args, env.server_port, instruction, results_dir,
                                         {"OSWORLD_CLIENT_PASSWORD": VERIFIED_VM_PASSWORD},
                                         env.chromium_port if args.browser_agent else 0)
        sys.stdout.write(f"Agent {status} after {time.monotonic() - started:.0f}s\n")
        sys.stdout.flush()
        declared_infeasible = os.path.isfile(marker)
        if declared_infeasible:
            env.step("FAIL", pause=0)
            sys.stdout.write("Agent declared the task infeasible; recorded FAIL.\n")
            sys.stdout.flush()

        sys.stdout.write("Evaluating...\n")
        sys.stdout.flush()
        score = await asyncio.to_thread(env.evaluate)
        sys.stdout.write(f"RESULT score={score} agent={status}\n")
        sys.stdout.flush()
        save_run_record(results_dir, env, args, {"score": score, "agent_status": status,
                                                 "agent_seconds": round(time.monotonic() - started),
                                                 "declared_infeasible": declared_infeasible,
                                                 "benchmark": "osworld-verified"})
    finally:
        env.close()


def main() -> int:
    try:
        asyncio.run(run(parse_args()))
    except AbortRun as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

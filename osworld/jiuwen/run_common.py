#!/usr/bin/env python3
"""Helpers shared by the task runners.

Runner-layer only: ``save_run_record`` needs ``DesktopEnv``, so this must not
be imported from ``jiuwen/tools/`` -- the agent process builds its tools in
.venv-cua and should not drag the provider/evaluator stack in with them.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time

from desktop_env.desktop_env import DesktopEnv

from jiuwen.benchmark_integrity import benchmark_integrity_enabled
from jiuwen.run_switches import switch_values, switch_flags

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CUA_PYTHON = os.path.join(REPO_ROOT, ".venv-cua",
                          *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")))
CHILD = os.path.join(REPO_ROOT, "jiuwen", "openjiuwen_agent.py")


def run_agent_child(args: argparse.Namespace, server_port: int, instruction: str, results_dir: str,
                    extra_env: dict[str, str] | None = None, chromium_port: int = 0) -> str:
    """Run the agent process; return 'completed', 'failed (exit N)' or 'timeout'."""
    instruction_file = os.path.join(results_dir, "instruction.txt")
    with open(instruction_file, "w", encoding="utf-8") as f:
        f.write(instruction)
    cmd = [CUA_PYTHON, CHILD, "--task-id", args.task_id, "--server-port", str(server_port),
           "--instruction-file", instruction_file, "--results-dir", results_dir,
           "--max-iterations", str(args.max_iterations),
           "--autosave-every", str(args.autosave_every), "--eval-version", args.eval_version,
           "--chromium-port", str(chromium_port),
           # One workspace per run: openjiuwen writes its workspace files under a
           # cross-process lock with a 5 min timeout, so parallel runs sharing the
           # default workspace stalled at startup (smoke 2026-10-06: 20 min, 4 timeouts).
           "--workspace", os.path.join(results_dir, "workspace")]
    if getattr(args, "completion_confirmation", False):
        cmd.append("--completion-confirmation")
    cmd += switch_flags(args)
    log_path = os.path.join(results_dir, "agent.log")
    sys.stdout.write(f"Agent log: {log_path}\n")
    sys.stdout.flush()
    if chromium_port:
        # openjiuwen opens <cwd>/logs/browser_agent.log with mode "w", so parallel
        # runs overwrite each other's per-step browser trace; keep one per run.
        extra_env = {"OPENJIUWEN_BROWSER_AGENT_LOG_FILE": os.path.join(results_dir, "browser_agent.log"),
                     **(extra_env or {})}
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, cwd=REPO_ROOT, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8", **(extra_env or {})},
                                start_new_session=os.name != "nt")
        try:
            code = proc.wait(timeout=args.time_budget or None)  # 0 = no limit
        except subprocess.TimeoutExpired:
            # Kill the whole process tree, not just the child.
            if os.name == "nt":
                subprocess.run([shutil.which("taskkill") or "taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               capture_output=True)
            else:
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            return "timeout"
    if code == 3:  # openjiuwen_agent.EXIT_AGENT_ERROR
        return "stopped with an agent error (e.g. max iterations)"
    return "completed" if code == 0 else f"failed (exit {code})"


class MissingEnvError(RuntimeError):
    """A required environment variable is unset; a runner's entry point reports it and exits 1."""


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise MissingEnvError(f"{name} is not set. Add it to .env (see jiuwen/docs/JIUWEN_SETUP.md).")
    return value


# Host-side imports some OSWorld 1.0 graders need that OSWorld-V2 dropped from its
# default deps (upstream #225): without them those tasks score 0 however right the
# agent is (multi_apps 26150609's test suite imports pygame -- the agent's fix
# passed 200/200 once it could run). pygame is in no extra; easyocr is in [full].
V1_GRADER_MODULES = {
    "pygame": "uv pip install pygame  (multi_apps 26150609; `uv sync` removes it again)",
    "easyocr": "uv sync --frozen --extra full  (multi_apps 02ce9a50, compare_image_text)",
}


def missing_v1_grader_modules() -> list[str]:
    """Install hints for the V1_GRADER_MODULES this environment cannot import."""
    import importlib.util
    return [hint for mod, hint in V1_GRADER_MODULES.items() if importlib.util.find_spec(mod) is None]


def _read_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_run_record(results_dir: str, env: DesktopEnv, args: argparse.Namespace, score) -> None:
    """Persist the score (dict-form included -- v2 rubrics return per-dimension
    partials that were previously only ever printed) and keep the files the
    evaluator pulled out of the guest.

    env.evaluate() has already downloaded every file its getters asked for into
    env.cache_dir (get_vm_file writes there), so a failed run can be diagnosed
    by opening the artifact the evaluator actually scored instead of inferring
    it from screenshots. We copy rather than re-fetch: nothing extra is asked of
    the guest, and the container is about to be destroyed.
    """
    os.makedirs(results_dir, exist_ok=True)
    record = {"task_id": args.task_id, "eval_version": args.eval_version,
              "browser_agent": getattr(args, "browser_agent", False),
              "completion_confirmation": getattr(args, "completion_confirmation", False),
              **switch_values(args),
              "settings": _read_json(os.path.join(results_dir, "settings.json")),
              "reasoning_effort": os.environ.get("REASONING_EFFORT") or None,
              "benchmark_integrity": benchmark_integrity_enabled(),
              "model": os.environ.get("MODEL_NAME"), "score": score,
              "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        with open(os.path.join(results_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2, default=str)
    except Exception as exc:  # noqa: BLE001 - never fail a finished run over bookkeeping
        sys.stdout.write(f"WARNING: could not write result.json: {exc}\n")
        sys.stdout.flush()

    cache_dir = getattr(env, "cache_dir", None)
    if not cache_dir or not os.path.isdir(cache_dir):
        sys.stdout.write("WARNING: no cache_dir to copy artifacts from\n")
        sys.stdout.flush()
        return
    dest = os.path.join(results_dir, "artifacts")
    try:
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(cache_dir, dest)
        sys.stdout.write(f"Artifacts saved to {dest}\n")
        sys.stdout.flush()
    except Exception as exc:  # noqa: BLE001
        sys.stdout.write(f"WARNING: could not copy artifacts: {exc}\n")
        sys.stdout.flush()

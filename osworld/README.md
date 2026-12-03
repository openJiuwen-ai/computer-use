[简体中文](./README_CN.md)

# openJiuwen CUA agent on OSWorld-Verified

This folder holds the agent and harness behind openJiuwen's **93.5%** on
[OSWorld-Verified](https://github.com/xlang-ai/OSWorld) (337.71 / 361 tasks,
Claude Opus 5, 100 GUI steps). The code is the scored code, exported from
[`kwangyy/OSWorld@e141f008`](https://github.com/kwangyy/OSWorld/tree/e141f008bc99e194279707ca3f67901ca289ec38).
It differs from that commit only in two READMEs that now point here, internal
notes left out, one dependency pin that PyPI no longer serves, and style edits
that this repository's code check requires and that do not change behavior (see
[`SOURCE.md`](SOURCE.md)).

The agent is agent-core's desktop agent (`create_cua_agent` in
[openJiuwen-ai/agent-core](https://github.com/openJiuwen-ai/agent-core)). It
acts on window screenshots and sends input with pyautogui and xdotool. It is not
this repository's `computer_use_agent`, and it does not use this repository's
SDK or drivers.

## Method

A fixed model inside a harness of three mechanisms:

- **Probing before acting.** Before the first action, a gate loads the
  skills of the applications the task needs, probes the files and applications
  the task names, and decides feasibility. It ends a task as infeasible only with
  evidence. The gate has no GUI input and no file-writing tools; its probe
  shell is held to looking by its prompt only. Its notes go to the agent with
  every model call.
- **State and context management.** Task-wide facts stay at the start of the
  context. Only the last 3 window captures stay in full. The harness tracks what
  the model cannot see: the GUI steps left, unsaved edits per window, and calls
  that keep failing the same way.
- **Verifying after acting.** Each input is aimed in the pixels of a capture of
  its window and is sent only if that window can be brought to the front. Each
  desktop action replies with a success or failure mark, and a successful input
  also returns a fresh capture of its window.

## Results

| Domain | Tasks | Score | Success rate |
| :--- | ---: | ---: | ---: |
| Chrome | 46 | 36.94 | 80.3% |
| GIMP | 26 | 26.00 | 100.0% |
| LibreOffice Calc | 47 | 46.00 | 97.9% |
| LibreOffice Impress | 47 | 45.90 | 97.7% |
| LibreOffice Writer | 23 | 23.00 | 100.0% |
| Multi-apps | 93 | 83.20 | 89.5% |
| OS | 24 | 24.00 | 100.0% |
| Thunderbird | 15 | 14.00 | 93.3% |
| VLC | 17 | 16.67 | 98.1% |
| VS Code | 23 | 22.00 | 95.7% |
| **Total** | **361** | **337.71** | **93.5%** |

- Task set: `evaluation_examples/test_nogdrive.json` (361 tasks: the 369 of
  OSWorld-Verified without the 8 Google Drive tasks).
- Model: `anthropic/claude-opus-5` through OpenRouter. On a failed model call the
  harness retries, then switches to `anthropic/claude-opus-4.8`.
- Budget: 100 GUI actions per task. Looking at the screen, reading files and
  shell commands do not count.
- The score combines one full run per domain, made between 2026-10-26 and
  2026-11-04 with this harness. The Chrome, GIMP, Impress and second-half
  multi-apps runs used exactly this commit. Single runs vary: some tasks pass and
  fail across repeated runs of the same configuration.

## Layout

| Path | Contents |
| :--- | :--- |
| `jiuwen/run_parallel.py` | Runs a list of tasks in parallel and prints a scoreboard |
| `jiuwen/run_task_verified.py` | Runs one task: starts the VM, runs the agent, grades the VM |
| `jiuwen/openjiuwen_agent.py` | Builds the agent on agent-core's `create_cua_agent` |
| `jiuwen/gate.py` | The read-only gate before the first action |
| `jiuwen/rails/` | Step budget, save reminder, gate notes, model fallback, integrity guard |
| `jiuwen/cua_bridge/` | Points agent-core's desktop tools at the OSWorld VM |
| `jiuwen/tools/`, `jiuwen/skills/` | OSWorld tools (file inspection, infeasible) and per-application skills |
| `jiuwen/requirements-cua.txt` | The agent's pinned environment, including agent-core `f2a2aa19` |
| `tests/` | Unit tests of the harness |

## Reproduce

The agent runs on the host and controls an OSWorld VM in Docker. You need your
own OSWorld checkout for the tasks, the VM image and the graders.

### Prerequisites

- Linux with KVM, or Windows 11 with Docker Desktop (WSL2 backend). macOS is not
  supported: Docker on macOS has no KVM.
- `git`, [`uv`](https://astral.sh/uv), Docker.
- An [OpenRouter](https://openrouter.ai/) API key.
- Disk: about 37 GB for the VM image, about 20 MB of results per task.
- Memory: about 5 GB per VM that runs at the same time.

### 1. Checkouts

Clone this repository and OSWorld side by side:

```bash
git clone -b osworld-challenge https://github.com/openJiuwen-ai/computer-use
git clone https://github.com/xlang-ai/OSWorld
cd OSWorld
git checkout b138d348
# the agp_client submodule has an SSH url; fetch it over HTTPS
git -c url."https://github.com/".insteadOf="git@github.com:" submodule update --init mm_agents/surferH/agp_client
uv sync --frozen --python 3.12        # .venv: DesktopEnv and the graders
export OSWORLD_VERIFIED_ROOT="$PWD"   # Windows: $env:OSWORLD_VERIFIED_ROOT = $PWD
```

The checkout stays unmodified. Use Python 3.12: newer versions have no
`paddlepaddle` wheels.

### 2. Agent environment

From this folder (`computer-use/osworld`):

```bash
cd ../computer-use/osworld                        # from the OSWorld checkout of step 1
export PYTHONPATH="$OSWORLD_VERIFIED_ROOT:$PWD"   # Windows: $env:PYTHONPATH = "$env:OSWORLD_VERIFIED_ROOT;$PWD"
uv venv -p 3.12 .venv-cua
uv pip install --python .venv-cua/bin/python --no-deps -r jiuwen/requirements-cua.txt
# Windows: --python .venv-cua\Scripts\python.exe
```

Set `OSWORLD_VERIFIED_ROOT` and `PYTHONPATH` in the shell, not in `.env`, and
keep them for every later command. The runner reads `OSWORLD_VERIFIED_ROOT`
before it loads `.env`. `PYTHONPATH` lets the processes, which start in the
OSWorld checkout, import both OSWorld's `desktop_env` and this folder's `jiuwen`.

The agent and the graders use separate environments on purpose. openjiuwen needs
newer versions of some libraries that the graders also use, so one shared
environment could change scores. `uv pip check` reports a few missing packages
(openjiuwen's agent-team router and telemetry extras, and keyring's Linux
backends); the desktop agent does not import them.

### 3. Docker and KVM

```bash
docker run --rm --device /dev/kvm busybox ls -la /dev/kvm
```

This must print a device line. The runner does not run without KVM. On Windows
it tries to load the KVM module in Docker Desktop's WSL VM
(`jiuwen/ensure_kvm.py`) and stops if that fails; by hand:
`wsl -d docker-desktop -u root -e modprobe kvm_intel` (`kvm_amd` on AMD). On
Linux it reports `/dev/kvm` to OSWorld's Docker provider without checking, so
without KVM the VM container fails to start.

### 4. VM image

The first run downloads `Ubuntu.qcow2.zip` (12,273,896,463 bytes) into
`$OSWORLD_VERIFIED_ROOT/docker_vm_data/` and unzips it (24.5 GB). To download it
yourself, resumably:

```bash
mkdir -p "$OSWORLD_VERIFIED_ROOT/docker_vm_data" && cd "$OSWORLD_VERIFIED_ROOT/docker_vm_data"
curl -L -C - --retry 5 -o Ubuntu.qcow2.zip \
  https://huggingface.co/datasets/xlangai/ubuntu_osworld/resolve/main/Ubuntu.qcow2.zip
unzip Ubuntu.qcow2.zip
```

Unzip it before the first parallel run, so that runs do not race to extract it.
Keep `Ubuntu.qcow2`.

### 5. `.env`

Create `.env` in this folder. Do not commit it.

```env
OPENROUTER_API_KEY=<your key>
OPENROUTER_API_BASE=https://openrouter.ai/api/v1
MODEL_NAME=anthropic/claude-opus-5
# optional: web search for the agent (any one key enables it; the gate does not search)
PERPLEXITY_API_KEY=
# residential proxy for the tasks marked "proxy": true; without one, pass --no-proxy
# PROXY_CONFIG_FILE=/absolute/path/to/proxy.json
```

- `MODEL_NAME` is required in practice: without it the runner uses Sonnet 5.
- The scored runs had web search on (Perplexity). agent-core also accepts
  `BOCHA_API_KEY`, `JINA_API_KEY` or `SERPER_API_KEY`.
- The scored runs used a residential proxy for the tasks that OSWorld marks
  `"proxy": true`. `PROXY_CONFIG_FILE` uses the format of
  `evaluation_examples/settings/proxy/dataimpulse.json`, with real credentials.
  `--proxy` is on by default: without a usable `PROXY_CONFIG_FILE`,
  `run_parallel` stops before the first run. Without a proxy, add `--no-proxy`
  to the commands in steps 6 and 7. Tasks marked `"proxy": true` then run
  without one and some can fail, the Chrome smoke-test task among them.

### 6. Smoke test

From this folder:

```bash
"$OSWORLD_VERIFIED_ROOT/.venv/bin/python" jiuwen/run_parallel.py --verified --max-parallel 2 --tag smoke \
  chrome/06fe7178-4491-4589-810f-2e2bc9502122 \
  libreoffice_calc/04d9aeaf-7bed-4024-bedb-e10e6f00eb7f \
  gimp/045bf3ff-9077-4b86-b483-a1040a949cff
```

All three should score 1 (the Chrome task needs the proxy). The GIMP
task is infeasible, so the gate ends it before the agent starts. Each task takes
about 10 to 30 minutes, longer on a busy host.

### 7. Full run

```bash
"$OSWORLD_VERIFIED_ROOT/.venv/bin/python" jiuwen/run_parallel.py --verified --max-parallel 3 --tag full \
  $("$OSWORLD_VERIFIED_ROOT/.venv/bin/python" -c "import json, os; m = json.load(open(os.path.join(os.environ['OSWORLD_VERIFIED_ROOT'], 'evaluation_examples/test_nogdrive.json'))); print(' '.join(f'{d}/{t}' for d, ts in m.items() for t in ts))")
```

- Results: `results/cua_bridge/<domain>_<uuid8>_<tag>/`, with `result.json`
  (score, model, switches, and the commits of this repository and agent-core,
  so its settings fingerprint differs from the scored runs'), `agent.log` and
  `trajectory.jsonl`.
- Per-task runner logs: `results/cua_bridge/_parallel_logs_<tag>/task_<run>.log`.
  The scoreboard goes to standard output only; redirect it (for example
  `nohup … > full.log 2>&1 &`).
- `run_parallel` exits 1 and names each run that produced no score or whose agent
  did not finish normally. Treat those as harness faults and run them again.
- Cost and time, measured on the Chrome, GIMP, Impress and multi-apps runs:
  $1.19 to $3.07 and 3.5 to 9 minutes of agent time per task, at OpenRouter list
  prices. A full run of 361 tasks costs about $900.
- Start long runs detached (`nohup` on Linux, `Start-Process` on Windows).
- The commands in steps 6 and 7 and in Tests are bash. On Windows run them from
  Git Bash, with `.venv/Scripts/python.exe` and `.venv-cua/Scripts/python.exe`
  in place of the `bin/python` paths.

### Tests

From this folder, with `PYTHONPATH` set as in step 2:

```bash
uv run --no-project --with pytest --python .venv-cua/bin/python pytest -q \
  $(ls tests/test_jiuwen_*.py | grep -v "run_common\|v1_grader_deps") \
  --deselect tests/test_jiuwen_run_switches.py::test_proxy_problem_rejects_the_repos_placeholder_template \
  --deselect tests/test_jiuwen_env_snapshot.py::test_command_keeps_every_section_when_apps_are_missing
uv run --no-project --with pytest --python "$OSWORLD_VERIFIED_ROOT/.venv/bin/python" pytest -q \
  tests/test_jiuwen_run_common.py tests/test_jiuwen_v1_grader_deps.py
```

The second set tests the runner, so it runs in the OSWorld environment. Two
tests are left out because they assume another setup: the proxy test expects
OSWorld's files in this folder, and the snapshot test expects a host without
`python3` on `/usr/bin`. The snapshot test also fails in the original repository
on a Linux host.

## What the harness changes at run time

OSWorld's files are not edited. The runner changes these at run time:

- **Scripted waits.** Many GIMP graders export the result themselves and wait a
  fixed time for the export dialog. On a slow VM the file name lands on the
  canvas and no file is written. `jiuwen/verified_patches.py` multiplies the
  fixed waits of task setup by 3 and of the grader's scripted steps by 5. The
  grading logic does not change.
- **Temporary files.** A setup step leaves a file open in a temporary folder on
  Windows; the runner ignores the error when the folder is removed.
- **`/dev/kvm`.** OSWorld's Docker provider looks for `/dev/kvm` on the host,
  which Windows never has, and otherwise runs QEMU without KVM. The runner
  reports it present on every host; on Windows it first checks that Docker has
  it.
- **xdotool in the VM.** The image lacks it; the runner installs it offline from
  `jiuwen/guest_debs/`.
- **Desktop tools.** agent-core's desktop tools act on the desktop of the
  process that runs them. `jiuwen/cua_bridge/backend.py` points them at the VM.

## Known issues

- Some Chrome and multi-apps graders fetch live websites at grading time, so a
  correct run can score 0 (for example `chrome/b4f95342`, `chrome/fc6d8143`,
  `multi_apps/5990457f`).
- For a task marked `"proxy": true`, OSWorld's setup installs tinyproxy in the VM
  with `apt-get`, with a 120 s timeout. On an overloaded host that step times
  out, the browser shows only `chrome-error://chromewebdata/` pages, and the task
  scores 0 whatever the agent did. The task log then contains
  `apt-get install -y tinyproxy ... timed out`; run the task again. The timed-out
  `apt-get` also holds the dpkg lock, so the runner cannot install xdotool and the
  log says `xdotool is still missing`.
- A VM needs about 4 GB of free memory to start. Without it the task fails after
  300 s with `VM failed to become ready within timeout period`, and the VM
  container's log says `RAM_SIZE of 4 GB is too high`. Free memory or lower
  `--max-parallel`, then run the task again.
- On a Docker host shared with other jobs, OSWorld's port allocation inspects
  every container and crashes with `404 ... No such container` when another job
  removes one at that moment. The run gets no score; run the task again.
- Three graders cannot be passed as shipped: `chrome/6c4c23a1`,
  `multi_apps/e135df7c`, `multi_apps/da922383`.
- `compare_image_text` needs the Unix `file` command and scores 0 on a Windows
  host without it.
- If you stop a run by hand, remove only its own container (`docker rm -f <name>`).
  A blanket `docker rm` stops the other runs.

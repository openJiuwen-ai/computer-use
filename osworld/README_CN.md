[English](./README.md)

# openJiuwen CUA Agent 在 OSWorld-Verified 上的复现

本目录是 openJiuwen 在 [OSWorld-Verified](https://github.com/xlang-ai/OSWorld)
上取得 **93.5%**（337.71 / 361 题，Claude Opus 5，100 步 GUI 预算）所用的 Agent 和运行框架。
代码就是跑分时的代码，从
[`kwangyy/OSWorld@e141f008`](https://github.com/kwangyy/OSWorld/tree/e141f008bc99e194279707ca3f67901ca289ec38)
导出。与该 commit 的差别只有：两份改为指向本 README 的说明、未带入的内部笔记、一个 PyPI 已不再提供的依赖版本，
以及为通过本仓库代码检查所做、不改变行为的代码风格修改，见 [`SOURCE.md`](SOURCE.md)。

这个 Agent 是 agent-core 的桌面 Agent（[openJiuwen-ai/agent-core](https://github.com/openJiuwen-ai/agent-core)
里的 `create_cua_agent`）。它根据窗口截图操作，用 pyautogui 和 xdotool 发送输入。它不是本仓库的
`computer_use_agent`，也不使用本仓库的 SDK 和驱动。

## 方法

一个固定的模型，外加由三套机制组成的运行框架：

- **动手前先探查。** 第一个动作之前，门控先加载任务所需应用的技能，探查任务提到的文件和应用，
  并判断任务能不能做。它只有拿出证据，才会把任务判为不可行并结束。门控没有 GUI 输入和写文件的工具，
  它的探查 shell 只靠提示词约束为只看不改。它整理的简报在每次调用模型时都会附上。
- **状态与上下文管理。** 任务级的信息固定放在上下文开头，只保留最近 3 张完整的窗口截图。
  框架替模型记录它看不到的东西：剩余的 GUI 步数、每个窗口未保存的修改、以同样方式反复失败的调用。
- **动手后即验证。** 每个输入都在目标窗口截图的像素坐标上瞄准，只有在能把窗口切到最前面时才发送。
  每个桌面动作的回复都带成功或失败标记，输入成功时还附上一张新的窗口截图。

## 成绩

| 领域 | 题数 | 得分 | 成功率 |
| :--- | ---: | ---: | ---: |
| Chrome | 46 | 36.94 | 80.3% |
| GIMP | 26 | 26.00 | 100.0% |
| LibreOffice Calc | 47 | 46.00 | 97.9% |
| LibreOffice Impress | 47 | 45.90 | 97.7% |
| LibreOffice Writer | 23 | 23.00 | 100.0% |
| 多应用 | 93 | 83.20 | 89.5% |
| OS | 24 | 24.00 | 100.0% |
| Thunderbird | 15 | 14.00 | 93.3% |
| VLC | 17 | 16.67 | 98.1% |
| VS Code | 23 | 22.00 | 95.7% |
| **合计** | **361** | **337.71** | **93.5%** |

- 题目：`evaluation_examples/test_nogdrive.json`，即 OSWorld-Verified 的 369 题去掉 8 道 Google Drive 题。
- 模型：通过 OpenRouter 调用 `anthropic/claude-opus-5`。模型调用失败时先重试，再切换到 `anthropic/claude-opus-4.8`。
- 预算：每题最多 100 次 GUI 操作。看屏幕、读文件和 shell 命令不计入。
- 成绩由每个领域各一次全量运行汇总而成，运行时间为 2026-10-26 至 2026-11-04，都用这套框架。
  Chrome、GIMP、Impress 和多应用后半部分的运行用的正是这个 commit。单次运行有波动：
  同一配置重复运行时，有些题时过时不过。

## 目录

| 路径 | 内容 |
| :--- | :--- |
| `jiuwen/run_parallel.py` | 并行运行一批题目，并打印计分板 |
| `jiuwen/run_task_verified.py` | 运行一道题：启动虚拟机、运行 Agent、评分 |
| `jiuwen/openjiuwen_agent.py` | 基于 agent-core 的 `create_cua_agent` 组装 Agent |
| `jiuwen/gate.py` | 第一个动作之前的只读门控 |
| `jiuwen/rails/` | 步数预算、保存提醒、门控简报、备用模型、防作弊守卫 |
| `jiuwen/cua_bridge/` | 把 agent-core 的桌面工具接到 OSWorld 虚拟机上 |
| `jiuwen/tools/`、`jiuwen/skills/` | OSWorld 专用工具（读文件、声明不可行）和各应用的技能 |
| `jiuwen/requirements-cua.txt` | Agent 环境的锁定依赖，其中 agent-core 锁定在 `f2a2aa19` |
| `tests/` | 运行框架的单元测试 |

## 复现

Agent 运行在宿主机上，通过 Docker 控制 OSWorld 虚拟机。你需要自备一份 OSWorld 检出，
用来提供题目、虚拟机镜像和评分器。

### 前置条件

- 带 KVM 的 Linux，或 Windows 11 加 Docker Desktop（WSL2 后端）。不支持 macOS：macOS 上的 Docker 没有 KVM。
- `git`、[`uv`](https://astral.sh/uv)、Docker。
- 一个 [OpenRouter](https://openrouter.ai/) API key。
- 磁盘：虚拟机镜像约 37 GB，每道题的结果约 20 MB。
- 内存：同时运行的每个虚拟机约 5 GB。

### 1. 检出代码

把本仓库和 OSWorld 克隆到同一个目录下：

```bash
git clone -b osworld-challenge https://github.com/openJiuwen-ai/computer-use
git clone https://github.com/xlang-ai/OSWorld
cd OSWorld
git checkout b138d348
# agp_client 子模块登记的是 SSH 地址，改用 HTTPS 拉取
git -c url."https://github.com/".insteadOf="git@github.com:" submodule update --init mm_agents/surferH/agp_client
uv sync --frozen --python 3.12        # .venv：DesktopEnv 和评分器
export OSWORLD_VERIFIED_ROOT="$PWD"   # Windows：$env:OSWORLD_VERIFIED_ROOT = $PWD
```

这份检出保持原样，不做修改。请用 Python 3.12：更新的版本没有 `paddlepaddle` 的安装包。

### 2. Agent 环境

在本目录（`computer-use/osworld`）下：

```bash
cd ../computer-use/osworld                        # 从第 1 步的 OSWorld 目录进入
export PYTHONPATH="$OSWORLD_VERIFIED_ROOT:$PWD"   # Windows：$env:PYTHONPATH = "$env:OSWORLD_VERIFIED_ROOT;$PWD"
uv venv -p 3.12 .venv-cua
uv pip install --python .venv-cua/bin/python --no-deps -r jiuwen/requirements-cua.txt
# Windows：--python .venv-cua\Scripts\python.exe
```

`OSWORLD_VERIFIED_ROOT` 和 `PYTHONPATH` 要在 shell 里设置，不能写进 `.env`，后面每条命令都要保留它们。
运行器在加载 `.env` 之前就读取 `OSWORLD_VERIFIED_ROOT`。各个进程都在 OSWorld 检出目录下启动，
`PYTHONPATH` 让它们既能导入 OSWorld 的 `desktop_env`，也能导入本目录的 `jiuwen`。

Agent 和评分器故意用两个环境。openjiuwen 需要的部分库比评分器用的版本新，
共用一个环境可能改变评分结果。`uv pip check` 会报告几个缺失的包
（openjiuwen 多 Agent 团队的路由和遥测扩展，以及 keyring 在 Linux 上的后端），桌面 Agent 不会导入它们。

### 3. Docker 和 KVM

```bash
docker run --rm --device /dev/kvm busybox ls -la /dev/kvm
```

这条命令必须打印出一行设备信息。没有 KVM，运行器跑不起来。在 Windows 上，运行器会尝试在
Docker Desktop 的 WSL 虚拟机里加载 KVM 模块（`jiuwen/ensure_kvm.py`），加载失败就停止；手动加载：
`wsl -d docker-desktop -u root -e modprobe kvm_intel`（AMD 用 `kvm_amd`）。在 Linux 上，运行器不做检查，
直接告诉 OSWorld 的 Docker provider `/dev/kvm` 存在，所以没有 KVM 时虚拟机容器会启动失败。

### 4. 虚拟机镜像

第一次运行时，会把 `Ubuntu.qcow2.zip`（12,273,896,463 字节）下载到
`$OSWORLD_VERIFIED_ROOT/docker_vm_data/` 并解压（24.5 GB）。也可以自己下载，支持断点续传：

```bash
mkdir -p "$OSWORLD_VERIFIED_ROOT/docker_vm_data" && cd "$OSWORLD_VERIFIED_ROOT/docker_vm_data"
curl -L -C - --retry 5 -o Ubuntu.qcow2.zip \
  https://huggingface.co/datasets/xlangai/ubuntu_osworld/resolve/main/Ubuntu.qcow2.zip
unzip Ubuntu.qcow2.zip
```

在第一次并行运行之前解压好，免得几个运行同时去解压。解压后保留 `Ubuntu.qcow2`。

### 5. `.env`

在本目录下创建 `.env`，不要提交它。

```env
OPENROUTER_API_KEY=<你的 key>
OPENROUTER_API_BASE=https://openrouter.ai/api/v1
MODEL_NAME=anthropic/claude-opus-5
# 可选：Agent 的联网搜索（任意一个 key 即可开启；门控不做联网搜索）
PERPLEXITY_API_KEY=
# 为标记了 "proxy": true 的题目使用住宅代理；没有代理时加 --no-proxy
# PROXY_CONFIG_FILE=/absolute/path/to/proxy.json
```

- `MODEL_NAME` 实际上是必填的：不设的话，运行器会用 Sonnet 5。
- 跑分时开着联网搜索（Perplexity）。agent-core 也支持 `BOCHA_API_KEY`、`JINA_API_KEY` 或 `SERPER_API_KEY`。
- 跑分时，OSWorld 标记了 `"proxy": true` 的题目都走住宅代理。`PROXY_CONFIG_FILE` 的格式同
  `evaluation_examples/settings/proxy/dataimpulse.json`，填入真实的账号密码。
  `--proxy` 默认开启：没有可用的 `PROXY_CONFIG_FILE` 时，`run_parallel` 会在第一道题开始前退出。
  没有代理时，在第 6、7 步的命令里加 `--no-proxy`。标记了 `"proxy": true` 的题目会不走代理运行，
  其中部分可能失败，冒烟测试里的 Chrome 题就是其中之一。

### 6. 冒烟测试

在本目录下：

```bash
"$OSWORLD_VERIFIED_ROOT/.venv/bin/python" jiuwen/run_parallel.py --verified --max-parallel 2 --tag smoke \
  chrome/06fe7178-4491-4589-810f-2e2bc9502122 \
  libreoffice_calc/04d9aeaf-7bed-4024-bedb-e10e6f00eb7f \
  gimp/045bf3ff-9077-4b86-b483-a1040a949cff
```

三道题都应得 1 分（Chrome 那道题需要代理）。其中 GIMP 那道题不可行，
门控会在 Agent 启动前直接结束它。每道题约 10 到 30 分钟，宿主机繁忙时更久。

### 7. 全量运行

```bash
"$OSWORLD_VERIFIED_ROOT/.venv/bin/python" jiuwen/run_parallel.py --verified --max-parallel 3 --tag full \
  $("$OSWORLD_VERIFIED_ROOT/.venv/bin/python" -c "import json, os; m = json.load(open(os.path.join(os.environ['OSWORLD_VERIFIED_ROOT'], 'evaluation_examples/test_nogdrive.json'))); print(' '.join(f'{d}/{t}' for d, ts in m.items() for t in ts))")
```

- 结果：`results/cua_bridge/<domain>_<uuid8>_<tag>/`，包含 `result.json`（分数、模型、开关，以及本仓库和
  agent-core 的 commit，因此其中的配置指纹和原跑分时不同）、`agent.log` 和 `trajectory.jsonl`。
- 每道题的运行日志：`results/cua_bridge/_parallel_logs_<tag>/task_<run>.log`。计分板只输出到标准输出，
  需要自己重定向（例如 `nohup … > full.log 2>&1 &`）。
- `run_parallel` 以退出码 1 结束时，会列出没有出分、或 Agent 没有正常结束的运行。这些按运行框架故障处理，重跑即可。
- 成本和耗时（取自 Chrome、GIMP、Impress 和多应用的实测，按 OpenRouter 标价）：
  每题 1.19 到 3.07 美元，Agent 运行 3.5 到 9 分钟。361 题全量约 900 美元。
- 长时间运行请放到后台（Linux 用 `nohup`，Windows 用 `Start-Process`）。
- 第 6、7 步和测试部分的命令都是 bash。在 Windows 上请用 Git Bash 运行，并把 `bin/python` 路径换成
  `.venv/Scripts/python.exe` 和 `.venv-cua/Scripts/python.exe`。

### 测试

在本目录下，`PYTHONPATH` 按第 2 步设置：

```bash
uv run --no-project --with pytest --python .venv-cua/bin/python pytest -q \
  $(ls tests/test_jiuwen_*.py | grep -v "run_common\|v1_grader_deps") \
  --deselect tests/test_jiuwen_run_switches.py::test_proxy_problem_rejects_the_repos_placeholder_template \
  --deselect tests/test_jiuwen_env_snapshot.py::test_command_keeps_every_section_when_apps_are_missing
uv run --no-project --with pytest --python "$OSWORLD_VERIFIED_ROOT/.venv/bin/python" pytest -q \
  tests/test_jiuwen_run_common.py tests/test_jiuwen_v1_grader_deps.py
```

第二组测试针对运行器，所以要在 OSWorld 的环境里运行。有两个测试被排除，因为它们假定的是另一种环境：
代理测试要求 OSWorld 的文件就在本目录下，快照测试要求宿主机的 `/usr/bin` 里没有 `python3`。
快照测试在原仓库的 Linux 宿主机上也会失败。

## 运行时做的改动

OSWorld 的文件不做任何修改。运行器在运行时改了以下几处：

- **脚本里的固定等待时间。** 很多 GIMP 评分器会自己导出结果，并按固定时间等待导出对话框。
  虚拟机慢时，文件名会打到画布上，文件没有写出来。`jiuwen/verified_patches.py` 把任务准备阶段的固定等待放大 3 倍，
  把评分脚本步骤的固定等待放大 5 倍。评分逻辑不变。
- **临时文件。** 在 Windows 上，某个准备步骤会让一个文件在临时目录里保持打开；删除该目录时，运行器忽略这个错误。
- **`/dev/kvm`。** OSWorld 的 Docker provider 在宿主机上查找 `/dev/kvm`（Windows 上永远没有），
  找不到就让 QEMU 不用 KVM 运行。运行器在所有宿主机上都报告它存在；在 Windows 上会先确认 Docker 里有 KVM。
- **虚拟机里的 xdotool。** 镜像里没有 xdotool，运行器从 `jiuwen/guest_debs/` 离线安装。
- **桌面工具。** agent-core 的桌面工具操作的是运行它的那台机器的桌面。`jiuwen/cua_bridge/backend.py` 把它们指向虚拟机。

## 已知问题

- 部分 Chrome 和多应用题的评分器在评分时访问在线网站，所以做对了也可能得 0 分
  （例如 `chrome/b4f95342`、`chrome/fc6d8143`、`multi_apps/5990457f`）。
- 对标记了 `"proxy": true` 的题目，OSWorld 的准备步骤会用 `apt-get` 在虚拟机里安装 tinyproxy，超时时间 120 秒。
  宿主机负载过高时这一步会超时，浏览器里只剩 `chrome-error://chromewebdata/` 页面，不管 Agent 做得对不对都得 0 分。
  此时题目日志里会有 `apt-get install -y tinyproxy ... timed out`，重跑这道题即可。
  超时的 `apt-get` 还占着 dpkg 锁，运行器也装不上 xdotool，日志里会有 `xdotool is still missing`。
- 虚拟机启动需要约 4 GB 空闲内存。内存不够时，题目会在 300 秒后报 `VM failed to become ready within timeout period`，
  虚拟机容器的日志里会有 `RAM_SIZE of 4 GB is too high`。腾出内存或调小 `--max-parallel` 后重跑这道题。
- 宿主机的 Docker 和别的任务共用时，OSWorld 分配端口会逐个检查所有容器；如果此时别的任务正好删掉一个容器，
  就会报 `404 ... No such container` 并崩溃。这次运行没有分数，重跑这道题即可。
- 有三个评分器按原样无法通过：`chrome/6c4c23a1`、`multi_apps/e135df7c`、`multi_apps/da922383`。
- `compare_image_text` 需要 Unix 的 `file` 命令，在没有它的 Windows 宿主机上一律得 0 分。
- 手动停止某个运行时，只删除它自己的容器（`docker rm -f <name>`）。全部删除会把其他运行一起停掉。

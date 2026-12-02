# DeepAgent：从源码构建、安装与接入

[返回 README](../README_CN.md) | [English](deepagent.en.md) | [MCP 接入](mcp.md)

将 Computer Use DeepAgent 集成到应用中，或为已有 openJiuwen DeepAgent 增加电脑操作工具。

## 1. 准备环境

按[源码构建指南](build-from-source.md)准备 Rust、系统工具链和桌面权限。DeepAgent 使用 Python 3.11–3.13；下面的命令选择 3.12。

## 2. 安装源码并构建后端

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra agent
```

SDK、MCP 和 Agent 代码以 editable 方式安装到仓库的 `.venv`，同时安装 openJiuwen 等 Agent 依赖。此命令选择 Python 3.12。已有 Python 3.11 或 3.13 环境也可选择对应版本。以下命令均在仓库根目录执行。

构建或准备原生后端，并检查桌面访问条件：

```bash
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

## 3. 创建电脑操作 Agent

通过 wheel 安装时选择 `agent` extra，其中包含 MCP，并要求 `openjiuwen>=0.1.19.post3`。

通过 openJiuwen 的 `ModelClientConfig`、`ModelRequestConfig` 配置支持工具调用和图片输入的模型。以下示例从 `MODEL_PROVIDER`、`API_BASE`、`API_KEY`、`MODEL_NAME` 环境变量读取服务提供方、地址、密钥和模型名称。

`ComputerUseAgent` 继承 DeepAgent 的标准 `invoke()`、`stream()` 接口，也可交给 `Runner` 执行。模型使用 openJiuwen 原生配置构建，后续消息复用 `conversation_id`：

```python
import asyncio
import os

from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig

from computer_use_agent import create_agent


async def main():
    model = Model(
        model_client_config=ModelClientConfig(
            client_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
            api_base=os.environ["API_BASE"],
            api_key=os.environ["API_KEY"],
        ),
        model_config=ModelRequestConfig(model=os.environ["MODEL_NAME"]),
    )
    async with create_agent(model) as agent:
        conversation_id = "desktop-conversation"
        print(await agent.invoke({"query": "列出正在运行的应用", "conversation_id": conversation_id}))
        async for chunk in agent.stream({"query": "查看计算器窗口", "conversation_id": conversation_id}):
            print(chunk)


asyncio.run(main())
```

将上面的完整示例保存为 `desktop_agent.py`，在源码仓库根目录运行：

```bash
uv run --python 3.12 --no-sync python desktop_agent.py
```

先核对应用枚举结果，再用流式调用检查实际窗口文字和截图。应用枚举成功仅验证本机后端调用，完整桌面访问还需所需权限和实际观察结果。

`AgentConfig.allow_global_input` 默认开启。设为 `False` 可限制本地 MCP 会话的全局输入。通过 `AgentConfig.mcp` 配置 `McpConfig` 可连接其他 MCP 宿主。异步上下文在对话结束时清理电脑操作会话。

## 4. 接入已有 openJiuwen 项目

宿主项目同样使用 Python 3.11、3.12 或 3.13。在宿主项目目录中，将本仓库作为 editable 依赖安装到宿主项目的环境：

```bash
uv add --editable /absolute/path/to/computer-use --extra agent
```

将路径替换为已完成后端构建的源码仓库路径。使用 pip 管理环境时，在宿主环境中运行 `python -m pip install -e "/absolute/path/to/computer-use[agent]"`。随后复用项目已有的模型配置；默认 MCP 子进程使用宿主的 Python 环境，因此该环境也需安装这些依赖。

已有 openJiuwen DeepAgent 应用也可以通过 `ComputerUseToolkit` 接入标准工具集合：

```python
from openjiuwen.harness import create_deep_agent

from computer_use_agent import ComputerUseToolkit


async def run(model):
    async with ComputerUseToolkit() as desktop:
        agent = create_deep_agent(
            model,
            tools=desktop.tools,
            system_prompt=desktop.system_prompt,
            parallel_tool_calls=False,
            enable_tool_resilience_rail=False,
            enable_sys_operation=False,
            enable_read_image_multimodal=True,
        )
        return await agent.invoke({"query": "列出正在运行的应用"})
```

## 5. 直接使用 CLI

同一个 Agent 也可以通过 CLI 直接运行。首次执行 `uv run --python 3.12 --no-sync computer-use-agent --init-config`，在生成的 `~/.computer-use/agent/config.json` 中填写 `model`、`provider`、`api_base`、`api_key`，随后进入对话或执行单次任务：

```bash
uv run --python 3.12 --no-sync computer-use-agent
uv run --python 3.12 --no-sync computer-use-agent "打开预定会议表单，停在提交前"
```

命令行选项可通过 `uv run --python 3.12 --no-sync computer-use-agent --help` 查看。

模型历史按观察范围保留截图。新截图与同一范围的现有截图完全相同时，引用已有图片；截图像素和坐标保持原样。
文字历史只折叠完全相同的完整树，保留不同的完整树、diff 和操作回执。

Agent 在需要时获取应用目录。用 `--desktop-check` 或 `AgentConfig(check_desktop=True)` 可在首次模型请求前
额外检查一次应用目录。诊断失败会记录原因，其他操作仍按各自需要的能力执行。

用 `--pause-on-user-input` 或 `AgentConfig(pause_on_user_input=True)` 可在检测到近期键鼠活动时暂停派发。
桌面空闲后，Agent 会收到重新观察的提示，原调用不会派发。最多等待 60 秒。暂停检查作用于两次桌面调用之间，
依赖 Agent 所在桌面会话提供的空闲时间。分别使用
[macOS Core Graphics](https://developer.apple.com/documentation/coregraphics/cgeventsourcestateid)、
[Windows GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)
和 [X11 Screen Saver Extension](https://www.x.org/releases/X11R7.7/doc/scrnsaverproto/saver.pdf)。

## 6. 把重复操作编译成 Python 应用包

在仓库根目录启动已配置好模型和本机驱动的 Agent。下面的命令也安装 Calc 文件验收所需的 openpyxl。

```bash
uv run --extra agent --extra compile computer-use-agent
```

在 macOS 上可以这样体验：

1. 说「用计算器算 17 + 25，告诉我显示的结果」。完成后说「把刚才这个操作编译一下」。
2. Agent 会给出方法名、草稿位置和验收状态。下一次说「用计算器算 83 + 19」。Agent 可以用新参数运行草稿，核对界面显示和实际返回值，通过后发布 `calculator.calculate`。
3. 重开 Agent 后照常提出新计算。要扩充范围，可以说「把上次的计算方法改成支持负数」，然后用新的负数运算验证。另一次任务可以教它读取当前显示值，发布为同一包中的 `calculator.read_display`。
4. 对已打开的 LibreOffice Calc 工作簿，给出本地 `.xlsx` 绝对路径、工作表、A1 区域和小数位数。格式化和保存后说「编译刚才的任务」。Agent 回读源文件，在临时工作簿上用不同参数验证，并检查值和范围外的格式。已发布的 `calc.format_number_range` 可以完成复合请求中的格式化部分，之后由 Agent 继续其余工作。

CLI 的 `/compile` 也可以编译上一项任务。`/debug` 显示任务 ID，`/compile <任务 ID>` 可以选择已记录的任务。要在重启后延续同一段 Compile 讨论，可在启动 CLI 时使用相同的 `--conversation-id <名称>`。新对话可以检索整座已发布的应用库。

### 从 Python 调用

生成的应用包和草稿默认保存在用户目录 `~/.computer-use/agent/compile`。如需自定义位置，可在 CLI 配置或 `AgentConfig` 中将 `compile_dir` 指向仓库之外的目录。发布后，在仓库根目录执行以下命令即可从 Python 导入应用包。

```bash
PYTHONPATH="$HOME/.computer-use/agent/compile" uv run --extra agent --extra compile python
```

```python
from computer_use import Computer
from compiled_apps.calculator import Calculator

with Computer() as computer:
    answer = Calculator(computer).calculate(left=83, operator="+", right=19)
    print(answer)
```

每个方法有独立版本，源码、说明和验证记录位于 `compiled_apps/<应用>/_methods/<方法>/<修订>/`。公开方法使用当前会话重新定位，并核对本次结果。草稿和失败的修订可在 `drafts/` 下查看。程序宿主也可调用 `await agent.compile_task(...)` 和 `await agent.run_program(program_id, parameters, version=...)` 来取得完整回执。配置 `compile_enabled=false` 可关闭 Compile 记录和方法选择。

### 测量复用收益

```bash
uv run --extra agent --extra compile python -m scripts.evaluation.compile_benchmark \
  --pairs 4 --output "$HOME/.computer-use/agent/benchmarks/calc-$(date +%Y%m%d-%H%M%S)"
```

基准使用 CLI 配置中的模型、本机 macOS MCP 和临时工作簿。每对试验使用相同的文件字节和任务请求，交替执行基线与复用。四对覆盖不同文档、表名、区域和精度，以及额外读取单元格的复合任务。每次独立回读保存的工作簿。每个任务的 `model_calls.jsonl` 保存提供方的 token 用量，`summary.json` 包含模型和原生命令次数、耗时、全样本和成功配对收益，以及单独计量的编译验收成本。回本次数按 token 和时间分别计算。

要复测用户已选好区域的场景，在新输出目录运行同一命令，将参数换成 `--pairs 2 --preselected --max-iterations 40` 并指定 `--output`。基准在两臂开始计时前都从 Calc 界面核对选区。两对分别覆盖纯格式化，以及格式化后继续读取批号。

## 7. 更新源码

按[源码构建指南](build-from-source.md#本地开发)更新 Python、Rust 或驱动。若宿主项目通过独立的环境引用本仓库，也需在该环境更新安装，再重启应用或重新创建 Agent／Toolkit 会话。

引擎调用与观察行为见[MCP 指南中的接口参考](mcp.md#4-接口使用参考)；开发出包见[打包说明](../PACKAGING.md)。

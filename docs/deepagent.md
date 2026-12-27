# DeepAgent：从源码构建、安装与接入

[返回 README](../README_CN.md) | [English](deepagent.en.md) | [MCP 接入](mcp.md) | [实时多模态上下文（实验）](realtime-context.md)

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

本地普通 CLI 使用 [流式短命令](short-commands.md)。指定外部 MCP 或使用浏览器模式时，CLI 沿用上面的 Agent。首次执行 `uv run --python 3.12 --no-sync computer-use-agent --init-config`，在生成的 `~/.computer-use/agent/config.yaml` 中填写 `model`、`provider`、`api_base`、`api_key`。如果已有 `config.json` 且没有 `config.yaml`，则继续使用原配置。随后进入对话或执行单次任务：

```bash
uv run --python 3.12 --no-sync computer-use-agent
uv run --python 3.12 --no-sync computer-use-agent "打开预定会议表单，停在提交前"
```

如需切换多个模型，可在同一文件中使用 [models 清单](examples/models.yaml)。`computer-use-agent --model-id work` 选择普通模型，悬浮窗支持选择全部模型。详见[模型选择和旧配置兼容](realtime.md)。

命令行选项可通过 `uv run --python 3.12 --no-sync computer-use-agent --help` 查看。

以下历史管理行为适用于 `create_agent` 的 DeepAgent 路径。普通短命令在当前任务内携带各轮回执与观察，任务结束后只保留对话，`/compact` 汇总早期对话。

模型历史按观察范围保留截图。新截图与同一范围的现有截图完全相同时，引用已有图片；截图像素和坐标保持原样。最新一批截图保持完整；更早的工具提示、点预览、坐标已失效的画面，以及同一应用后来的读取已经不再列出的窗口截图，会从历史里拿掉。
文字历史折叠完全相同的完整树。同一应用窗口再次出现后，较早的完整树和 diff 只保留窗口标题和关键事实；最新一次回复和最新一份完整树仍保持完整。同一应用后来的读取如果已经不再列出某个对话框或旧窗口，那份旧树也会收成标题和关键事实。窗口按应用名和窗口编号识别，保存或改名导致标题变化时仍视为同一窗口。模型打印或结果标注把窗口树夹在回执后面时，仍按树内的窗口标题登记和压缩。
每次模型调用前会附上一份任务状态板，记录任务原文、点名的路径和文件、这些目标的进展、文档内容和选中项、最近操作回执，以及各窗口的最新标题和文档内容。

Agent 在需要时获取应用目录。用 `--desktop-check` 或 `AgentConfig(check_desktop=True)` 可在首次模型请求前
额外检查一次应用目录。诊断失败会记录原因，其他操作仍按各自需要的能力执行。

用 `--pause-on-user-input` 或 `AgentConfig(pause_on_user_input=True)` 可在检测到近期键鼠活动时暂停派发。
桌面空闲后，Agent 会收到重新观察的提示，原调用不会派发。最多等待 60 秒。暂停检查作用于两次桌面调用之间，
依赖 Agent 所在桌面会话提供的空闲时间。分别使用
[macOS Core Graphics](https://developer.apple.com/documentation/coregraphics/cgeventsourcestateid)、
[Windows GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)
和 [X11 Screen Saver Extension](https://www.x.org/releases/X11R7.7/doc/scrnsaverproto/saver.pdf)。

## 6. 更新源码

按[源码构建指南](build-from-source.md#本地开发)更新 Python、Rust 或驱动。若宿主项目通过独立的环境引用本仓库，也需在该环境更新安装，再重启应用或重新创建 Agent／Toolkit 会话。

引擎调用与观察行为见[MCP 指南中的接口参考](mcp.md#4-接口使用参考)；开发出包见[打包说明](../PACKAGING.md)。

# 异步桌面 Agent

`computer_use_agent.async_agent` 支持 Windows 和 macOS 的桌面前台操作，使用 [realtime_interface](../../computer_use_engine/realtime_interface/README.md)。同一助手在一份连续对话中切换推理强度。前台独占设备，后台可复核进展和压缩旧历史。默认使用 DeepSeek Flash，也可选择阿里云百炼 Qwen4 35B A3B 或自定义视觉模型。

## Serial P 的维护入口

本目录承接实时桌面助手的 Serial P 正式实现，以 2026 年 12 月 28 日 23 时运行的版本为迁移基准。悬浮窗、命令行和 Python 入口共用 [AsyncAgent](agent.py) 和同一个 [Serial 循环](react.py)。后续直接在本目录维护，运行和打包均无需研究仓或实验调度器。

macOS 全局桌面沿用该版本的模型提示、切档协议和 SDK 观察格式。SDK 已提供树或变化报告时，直接交给模型，保留当轮编号。Windows 和限定窗口模式按平台能力提供可用命令。

## 桌面助手

安装包使用同一个 `AsyncAgent` 和 [Electron 悬浮窗](../cli/desktop)。桌面助手使用流式 Chat Completions，语音听写使用本地识别终稿。首次启动时如无可用模型，悬浮窗会打开配置页。选择 DeepSeek、百炼或自定义服务，确认服务地址（Base URL）和模型名，按需填写 API Key。菜单可显示自定义别名，请求使用模型名。

点击「测试连接」可用生成的纯色图片和文字检查流式回复。测试不采集桌面或麦克风，可能产生服务费用。点「保存并使用」开启会话。空闲且关麦后，正式版从「更多操作 → 模型」添加或切换模型，开发版点击模型名。在「管理模型」中可编辑模型、删除非当前模型，或用「设为默认」选择下次启动项。

桌面助手与完整模式共用 `~/.computer-use/agent/config.yaml` 顶层 `models` 中的 Chat Completions 模型。只有旧版 `config.json` 时会沿用它。新填的 API Key 存入系统凭据库，两种模式共用该条目的 `api_key_ref`。在任一模式下编辑或删除共享条目都会影响另一模式。预设还可从 `DEEPSEEK_API_KEY` 或 `DASHSCOPE_API_KEY` 环境变量读取密钥，切换模型时不会把变量值写入文件。

桌面助手只显示 Chat Completions。若完整模式默认使用 Responses 或 Realtime，桌面助手会选择可用的 Chat Completions 模型，保留完整模式的默认项。没有可用的 Chat Completions 模型时，面板会提示配置，原有模型继续保留。两种模式的操作权限各自生效，桌面助手使用全局键鼠。

执行中可在浮窗里补充指令，面板显示当前阶段和耗时。回复开始后逐步显示正文，操作指令和后台复核内容不进入回复区。前台等待模型时可以编辑草稿。执行一批输入前，助手请求交还焦点。如果你正在打字，助手等输入空闲 900 毫秒后再接手，输入法组词期间会继续等待。实际输入期间浮窗允许鼠标点击到达下方应用。

macOS 可在半秒内连续按两次实体 Esc 停止任务，按键仍可能到达前台应用。打开 macOS 菜单栏「停止」或 Windows 托盘菜单，可以选「停止任务」「停止并退出」或「补充指令…」。macOS 按本次浮窗的进程号和窗口号从单次桌面截图、实时流与可见窗口目录中排除该窗口，浮窗下方的内容仍会发给模型。Windows 使用系统的窗口捕获保护。桌面安装包内置约 240 MB 的 SenseVoice Small，首次听写可离线加载。也可在「更多操作 → 设置 → 语音识别」中[校验、直接使用或导入本地 SenseVoice Small](../../docs/realtime.md#本机听写模型)。文字入口可独立使用。

请求发出后先显示「等待模型响应」，收到推理或正文后才更新状态。连续 35 秒没有推理或正文会提示超时。流式保活和空数据不延长等待，持续有输出的推理不限制总时长。未完成的回复不会派发动作，也不会自动重放。已派发的操作仍可能生效，请核对后再继续。

从源码启动需要 Python 3.11–3.13、Node.js 22.12+ 和平台构建环境。使用 `uv sync --python 3.12 --no-dev --extra desktop`，随后执行 `uv run --no-sync computer-use-build` 和 `uv run --no-sync openjiuwen-cua --async-agent`。发行包的用户无需准备这些工具。详见[桌面出包](../../PACKAGING.md#桌面助手安装包)。

### 历史压缩

浮窗使用独立的 `async_agent.compact_wait_tokens`，单位是 token，默认 524288（512K）。需要调整时，在已有配置的 `async_agent` 内增加下面的字段并重启应用。保留顶层模型列表和已有的桌面偏好。

```yaml
async_agent:
  compact_wait_tokens: 524288
```

JSON 配置在同一节内使用 `"compact_wait_tokens": 524288`。命令行用 `--compact-wait-tokens 524288`，Python 用 `AsyncAgent(scope="desktop", compact_wait_tokens=524288)`。该值为正整数，独立于旧版 Agent 的 `context_window`。按模型实际上下文容量设置，给单次输出留出余量。估算包含待发送的新观察。默认在 262,144 token（256K）时后台启动摘要。前台可继续操作，摘要完成后在下一轮应用。到 524,288 token（512K）时若摘要仍未完成，前台才等待。调高等待阈值不会推迟启动。小上下文模型若将等待阈值设为 256K 或更低，仍在该阈值的 90% 启动，以留出异步处理时间。

### 浮窗运行日志

浮窗在本机自动保存 `~/.computer-use/logs/desktop/<会话 ID>/<轮次>.json`。在「更多操作 → 运行日志」中可打开目录或导出本会话已完成的轮次。中断时只记录已收到的内容，进程被强制退出或写入失败时可能没有该轮记录。

- `calls[].raw_output` 保留各角色在解析和历史纠正前返回的正文，包括换行、格式错误与截断片段。结合 `finish` 和 `error` 判断是否完整，通过 `id` 与 `inputs[].call` 核对实际执行情况。
- `calls[].image_usage` 记录当前截图的传输方式和历史截图的文件引用数、内联数及内联字节数。`compact_wait_tokens` 和 `events` 中的 `compact_*` 记录该轮阈值及压缩过程。

**模型输出可能复述用户指令、屏幕信息、文件路径或其他敏感内容。** 请先检查再分享日志或 ZIP。默认日志不另存请求正文、截图、AX 树、HTTP 认证头、隐藏推理原文或麦克风音频。

## 安装与运行

需要 Python 3.11 以上。按[项目说明](../../README_CN.md)准备 SDK。在仓库根目录执行以下命令。Windows 更新代码后请重新构建驱动和截图程序。

```sh
uv sync --python 3.12 --no-dev
uv run --no-sync computer-use-build
# 仅 macOS 检查辅助功能与屏幕录制权限
uv run --no-sync computer-use-permissions
```

用环境变量 `DEEPSEEK_API_KEY` 提供 DeepSeek 密钥。选择百炼时使用 `DASHSCOPE_API_KEY`。同一会话固定使用一种服务。所有模型均接收截图。DeepSeek 预设第一次使用某张图时直接内联，同时异步上传。后续请求优先复用 `file_id`。上传失败保留内联，文件申请一小时有效期，重置和关闭时尝试删除本次上传。设置 `CUA_DEEPSEEK_IMAGES=inline` 可关闭文件上传。百炼预设和自定义服务始终内联。

**自定义服务**需支持 OpenAI 兼容的 Chat Completions、内联图片（`image_url` 数据 URL）和 SSE 流式文本输出。地址可填写 API 根路径（如 `https://example.org/v1`）或完整的 `/chat/completions` 端点。请只使用可信服务，远程连接建议使用 HTTPS。自定义模式保留助手的快慢决策流程，推理强度由服务自身配置，不发送预设的专用推理参数。命令行仅从 `CUA_CUSTOM_API_KEY` 读取自定义密钥。使用无需认证的本地服务时请留空。

```sh
# macOS 可从 SDK 窗口目录选择一个应用和精确标题
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --app '应用名' --title '窗口标题'

# 主显示器、前台输入、跨应用切换
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop

# 百炼单次任务
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop --provider bailian --task '描述当前前台窗口的可见内容。'

# 自定义服务，请替换为实际服务地址和模型 ID
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop --base-url http://localhost:8000/v1 --model my-vision-model
```

默认进入交互式会话。运行中输入文本或 `/ask 问题`，后续决策会读到新消息。任务结束后发送新消息可沿用上下文。`/stop` 停止当前任务，`/new` 在空闲时清空历史，`/quit` 停止并退出。已交给操作系统的输入可能继续完成。

Windows 使用 `--desktop`，在已解锁的交互桌面上运行。请将目标窗口放在主显示器，截图只覆盖该屏。键盘输入作用于当前焦点，复杂文本可能使用系统剪贴板。普通应用可用开始菜单中的确切名称打开，`list_windows` 查询已运行应用的可见窗口。Windows 的窗口切换、访问和输入限制仍然生效。切换失败会停止本批后续输入。

**使用范围和数据**　请先用临时文稿在可监督的环境中试用。桌面模式使用全局输入，窗口或焦点变化可能使操作影响其他文稿。避免同时操作同一桌面。任务、对话历史、设备反馈、AX 树或 SDK 返回的变化及截图会发给所选模型服务。`--log-dir 目录` 可选，开启后会将含截图的完整请求、公开答复、设备回执与时序保存在本机各轮的 `session.json.gz`。日志可能包含敏感内容，请勿提交。

## Python 调用

```python
import asyncio

from computer_use_agent.async_agent import AsyncAgent


async def main():
    agent = AsyncAgent(scope="desktop")
    try:
        result = await agent.run("说明当前前台窗口中可见的内容。")
        return result["answer"]
    finally:
        await agent.aclose()


if __name__ == "__main__":
    asyncio.run(main())
```

在 Python 中，自定义服务可用 `AsyncAgent(scope="desktop", base_url="http://localhost:8000/v1", model="my-vision-model")`。如需认证，显式传入 `api_key`。

复用同一实例可继续对话。可选 `scope="window", app=应用名, title=精确标题`、`provider="bailian"`、`api_key=密钥` 和 `log_dir=目录`。用 `asyncio.create_task(agent.run(goal))` 启动，`agent.accepting` 为真时可调用 `agent.send(text)` 或 `agent.send(text, question=True)`。`agent.stop()` 后等待该任务结束。空闲时 `agent.reset()` 新建会话。`reported` 表示模型交付了答复，任务结果仍要查看实际界面或产物。

## 执行流程

1. [观察和输入](device.py)使用同一个同步 `Runtime`，用工作线程避免阻塞事件循环。决策接收当前截图和前台无障碍树。Windows 使用精简的 UIA 树，部分离屏分支、重复容器文本和详细排版可能省略。macOS 全局桌面直接使用 SDK 返回的树。附属菜单读取失败时保留主窗口控件。整树缺失时保留 SDK 缺失报告和当前截图，显式标记缺失，不沿用旧编号。macOS 连报告都缺失时返回观察错误。批内输入沿用同一决策帧，默认间隔 20 毫秒。失败时记录实际请求、错误和未发送的后续操作，不能确定效果的输入不自动重放。`issued` 统计进入 SDK 且未明确报告无效果的输入请求，实际结果以观察为准。
2. [前台循环](react.py)从 High 起步，可以直接回答或操作。`fact` 记录已确认的信息，之后每行一条操作。收到完整、正常结束的回复后才派发。操作后默认回到 Fast。Fast 单独写 `think 具体问题` 时，保留问题和交回回执，本轮不派发动作。High 需要在操作后继续判断时，首行写 `fact HIGH 笔记`，执行本批后由 High 读取新观察。`done` 返回用户答复。
3. [后台复核](progress.py)从连续第二轮 Fast 开始，最多一个任务在途，两次启动至少间隔三秒。复核只能提出建议，前台在下一个决策边界读取已完成的结果。收到 `HELP` 或连续两批出错时升至 High。用户新消息使前台重新深入判断。
4. [连续历史](history.py)只追加公开回复、真实反馈和新观察，切档不改写旧消息。按服务端用量校正估算，根据[历史压缩](#历史压缩)的阈值异步摘要已完成的旧前缀，失败保留原历史。后台调用没有设备操作权。
5. 窗口目录和前台统一使用带应用与标题的 `Wn` 引用。控件激活和坐标点击分别处理，反馈区分派发与已确认效果。桌面模式支持整栏替换，macOS 桌面还支持按原文选择。普通批次完成后重新观察，单独的 `wait` 只用截图检测稳定性，显式毫秒等待仍按指定时长执行。可无歧义纠正的输出按规范写入公开历史，原始输出保留在可选归档中。

## 其他入口

完整 `live` 安装下，`openjiuwen-cua` 沿用已有的传统模型或受限操作配置，无此配置时默认进入桌面助手。可显式选择 `--async-agent` 使用全局键鼠。需要 Responses 或 Realtime 时，用 `openjiuwen-cua --legacy` [配置模型](../../docs/realtime.md#在悬浮窗中配置模型)。已有实时模型时可加 `--realtime` 直接进入实时模式。

## 离线验证

以下测试使用模拟传输和设备，包含从公开 Agent 入口经过实时接口到 SDK 调用边界的验证。运行时无需密钥，不会实际操作桌面。

```sh
uv run --no-sync --with 'httpx>=0.27,<1' python -m unittest discover -s computer_use_agent/async_agent/tests
uv run --no-sync python -m unittest discover -s computer_use_engine/realtime_interface/tests
```

### Windows 实机验收

构建驱动后，在空闲桌面运行下列命令。脚本用本机 .NET Framework 的 C# 编译器创建两个临时窗体，由本地模拟模型读取实际观察并发出指令。它会实际移动鼠标、点击、输入和切换前台，运行期间请勿操作桌面。脚本核对窗体事件和前台进程，结束后关闭这两个窗体。无需密钥，截图和指令留在本机。

```powershell
uv run --no-sync --with 'httpx>=0.27,<1' python tests/manual/windows_async_agent.py
```

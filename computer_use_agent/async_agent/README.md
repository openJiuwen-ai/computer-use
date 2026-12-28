# 异步桌面 Agent

`computer_use_agent.async_agent` 支持 Windows 和 macOS 的桌面前台操作，使用 [realtime_interface](../../computer_use_engine/realtime_interface/README.md)。同一助手在一份连续对话中切换推理强度。前台独占设备，后台可复核进展和压缩旧历史。默认使用 DeepSeek Flash，也可选择阿里云百炼 Qwen4 35B A3B。

## 安装与运行

需要 Python 3.11 以上。按[项目说明](../../README_CN.md)准备 SDK。在仓库根目录执行以下命令。Windows 更新代码后请重新构建驱动和截图程序。

```sh
uv sync --python 3.12 --no-dev
uv run --no-sync computer-use-build
# 仅 macOS 检查辅助功能与屏幕录制权限
uv run --no-sync computer-use-permissions
```

用环境变量 `DEEPSEEK_API_KEY` 提供 DeepSeek 密钥。选择百炼时使用 `DASHSCOPE_API_KEY`。同一会话固定使用一种服务。模型须支持图片输入，无需单独的文件上传接口。

```sh
# macOS 可从 SDK 窗口目录选择一个应用和精确标题
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --app '应用名' --title '窗口标题'

# 主显示器、前台输入、跨应用切换
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop

# 百炼单次任务
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop --provider bailian --task '描述当前前台窗口的可见内容。'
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
    result = await agent.run("说明当前前台窗口中可见的内容。")
    return result["answer"]


if __name__ == "__main__":
    asyncio.run(main())
```

复用同一实例可继续对话。可选 `scope="window", app=应用名, title=精确标题`、`provider="bailian"`、`api_key=密钥` 和 `log_dir=目录`。用 `asyncio.create_task(agent.run(goal))` 启动，`agent.accepting` 为真时可调用 `agent.send(text)` 或 `agent.send(text, question=True)`。`agent.stop()` 后等待该任务结束。空闲时 `agent.reset()` 新建会话。`reported` 表示模型交付了答复，任务结果仍要查看实际界面或产物。

## 执行流程

1. [观察和输入](device.py)使用同一个同步 `Runtime`，用工作线程避免阻塞事件循环。决策接收内联截图和前台无障碍树。Windows 使用精简的 UIA 树，部分离屏分支、重复容器文本和详细排版可能省略。只有树暂时不可用且截图有效时才交付带错误信息的纯图观察，不沿用旧编号。批内输入沿用同一决策帧，默认间隔 20 毫秒。失败时记录实际请求、错误和未发送的后续操作，不能确定效果的输入不自动重放。`issued` 统计进入 SDK 且未明确报告无效果的输入请求，实际结果以观察为准。
2. [前台循环](react.py)从 High 起步，可以直接回答或操作。`fact` 记录已确认的信息，之后每行一条操作。收到完整、正常结束的回复后才派发。后续默认为 Fast，`think` 只交回 High，本次不会派发混写的操作。High 可用 `fact HIGH` 继续深入判断。`done` 返回用户答复。
3. [后台复核](progress.py)从连续第二轮 Fast 开始，最多一个任务在途，两次启动至少间隔三秒。复核只能提出建议，前台在下一个决策边界读取已完成的结果。收到 `HELP` 或连续两批出错时升至 High。用户新消息使前台重新深入判断。
4. [连续历史](history.py)只追加公开回复、真实反馈和新观察，切档不改写旧消息。按服务端用量校正估算，默认预算一百万 token。约 90% 时异步摘要已完成的旧前缀。约 95% 时等待摘要，失败保留原历史。后台调用没有设备操作权。

## 与旧入口的差异

此目录只保留单会话 Serial 路线。旧版 Dynamic、单独 Fast 档位与协议参数、纯 AX 运行、独立只读问答、文件上传及旧格式回放工具均已移除。命令行名称和 `AsyncAgent.run` 入口延续使用。其他目录下的 `computer-use-agent`、`openjiuwen-cua` 和语音面板不受影响。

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

# 异步桌面 Agent

`computer_use_agent.async_agent` 是一个独立入口，使用本仓的 `computer_use` SDK 和 DeepSeek Chat Completions。保留现有 `computer-use-agent`、`openjiuwen-cua` 的行为和配置。当前面向 macOS，AX 定位使用 SDK 返回的 `macos:screen` 坐标。

## 运行

在仓库根目录运行。需要 Python 3.11 以上、`httpx>=0.27,<1`、Pillow 及本仓 SDK 驱动。SDK 安装及辅助功能、屏幕录制权限说明见[仓库文档](../../README_CN.md)。

```sh
uv sync --python 3.12 --no-dev
uv run --no-sync computer-use-build
uv run --no-sync computer-use-permissions
```

通过环境变量 `DEEPSEEK_API_KEY` 提供密钥。默认请求使用 `deepseek-flash`，混合观察需要模型账号支持图片输入和 Files API。以下命令显式选择操作范围。

```sh
# 限定一个应用窗口，替换为 SDK 列出的应用名和精确标题
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --app '应用名' --title '窗口标题'

# 允许全桌面前台输入和跨应用操作
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop
```

输入一句话开始任务。运行时再输入普通文本可更新当前任务，任务结束后继续发送消息会沿用会话。用 `/ask 问题` 并行只读追问，`/stop` 停止，`/new` 开新会话，`/quit` 退出。已经派发给系统的输入可能仍会完成。也可以传 `--task '任务内容'` 执行一次后退出。

- `--observation hybrid` 为默认值。结合 AX 树和截图，Fast 可使用控件名称、引用编号和图像像素。`--observation ax` 只向模型发送文字观察。
- `--fast-effort off` 为默认值，另有 `low`、`high`、`max`。High 始终使用高强度推理。
- 混合观察默认使用 `--fast-protocol chat-end`。其他协议见 `--help`。
- 本模块使用前台输入。限定窗口时会校验所选窗口和输入范围，全局键盘事件仍取决于派发时的系统焦点。同一设备请只运行一个操作会话。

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

同一事件循环内复用实例即可保留历史。用 `asyncio.create_task(agent.run(goal))` 启动后，在 `agent.accepting` 为真时调用 `agent.send(text)` 或 `agent.send(text, question=True)`。构造时可传入同步回调 `on_event(kind, **data)` 接收 `accepted`、`side_answer`、`reply` 事件。用 `agent.stop()` 请求停止，并等待原任务结束。空闲时 `agent.reset()` 清空会话。

## 调度和观察

- [Runtime](runtime.py) 在同一个事件循环中调度 High、Fast、State、按需分析和用户追问。High 用原生工具分派、更新、等待、接回操作或直接操作。Fast 可以在 High 推理期间执行，完整动作行到达后即可派发。输入只有一个写入队列，控制权在动作批次之间移交。
- [Journal](journal.py) 记录公开事件。各角色读取各自的[历史视图](views.py)。High 的服务端推理字段仅在本轮内存中用于连续工具调用。State 发布的分析和 Fast 报告的事实按顺序进入记录。
- [观察与动作](device.py) 通过 [SDK 适配](sdk.py) 读取当前应用或指定窗口。全桌面混合模式并行采集 AX 和画面，操作目标绑定到决策时所见的观察。SDK 报错或效果未知时交回模型判断，不自动重放输入。
- [Fast 历史](fast_chat.py) 优先发送当前请求，再异步上传可复用的截图。历史优先引用已就绪的 `file_id`，必要时内联。当前图像直接随请求发送。默认 [Fast 窗口](fast_window.py) 为 256K tokens（262,144），依据服务端用量校准估算，80% 时准备增量摘要，95% 时压缩。图片数量及请求体字节限制也会影响历史保留。

## 数据与验证

任务、可见文字及混合模式的截图会发送至 DeepSeek。上传截图请求设置一小时过期，结束时尝试删除已取得 ID 的文件，删除结果取决于服务端。请在合适的测试环境运行。默认不开启本地会话归档。`--log-dir` 会保存完整的公开模型请求、回复、观察、截图、设备回执和时序，可能含敏感内容，请勿提交日志。

以下验证无需密钥和真实桌面。离线回放使用日志根目录下某个会话的目录，可验证记录中的请求来源与派发顺序，无法验证操作的实际效果。

```sh
uv run --no-sync --with 'httpx>=0.27,<1' python -m unittest discover -s computer_use_agent/async_agent/tests
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent.audit '会话目录'
```

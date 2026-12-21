# 用 Qwen Omni Realtime 观察窗口或调用桌面工具

用文字或语音交代任务。共享 macOS 窗口时，客户端在执行动作期间持续采样，将变化画面和工具回执交给模型判断下一步。整个任务使用同一条百炼 WebSocket 连接。默认模型为 `qwen3.8-omni-flash-realtime`，默认地域为北京。普通 `computer-use-agent` 和 SDK 同步接口保持原有行为。

## 运行一次观察

在源码根目录按[构建指南](build-from-source.md)准备 Python 3.12 和平台依赖。在已配置百炼环境变量的终端中执行以下命令。`DASHSCOPE_WORKSPACE_ID` 和 `DASHSCOPE_API_KEY` 必须属于同一地域的业务空间。请通过自己的密钥管理工具注入，勿将密钥放入命令参数或项目文件。

```sh
uv sync --python 3.12 --no-dev --extra realtime
uv run --no-sync computer-use-realtime --task "图中选中了哪一项？" --image sample.png --metrics
uv run --no-sync computer-use-realtime --audio question.wav --image sample.png --metrics
```

`--task` 和 `--audio` 二选一。文字模式将任务放入会话指令，用 100 毫秒本地生成的静音 PCM 提交首轮。无需准备录音，程序不会开启麦克风。该方式使用百炼实时音视频协议，文字、图像、工具回执和静音输入都可能产生费用。

`--audio` 接受 16 kHz 单声道 16 位 PCM WAV，也可用 `--audio -` 从管道接收无文件头的 s16le PCM。读到 EOF 后提交。可用 `--instructions` 补充会话要求，`--model` 和 `--region` 选择支持该协议的型号和地域。新加坡业务空间使用 `--region ap-southeast-1`。

使用 macOS 指定窗口时，先执行 `uv run --no-sync computer-use-build` 并检查屏幕录制权限。将应用显示名和标题换成实际值。

```sh
uv run --no-sync computer-use-realtime --audio question.wav \
  --app TextEdit --window "Example.txt" --fps 1 --metrics
```

- 默认 `observe` 模式只上传指定输入，不注册桌面工具。文字观察任务只取首帧。静态图片始终只发送一次。
- 发送音频时按需采样，默认最多每秒一帧。采样不排队，去除相同画面。图片按比例转为 JPEG，最长边不超过 1920 像素，短边不超过 1080 像素，Base64 编码后不超过 256 KiB。
- 仅选择一个标题完全匹配的窗口。窗口消失、重名或被替换时终止，不切换到全屏。
- 每轮图片前必须先有音频。服务确认提交后才请求模型响应。

## 显式启用桌面工具

```sh
uv sync --python 3.12 --no-dev --extra realtime --extra agent
uv run --no-sync computer-use-realtime --task "用计算器计算 37 乘 8，核对显示的结果" \
  --app "计算器" --window "计算器" --mode execute --fps 1 --max-calls 5 --metrics
```

**仅在受信任的任务和隔离环境中使用执行模式。** 该模式允许模型通过本地 MCP 运行 `computer_use` Python 代码和 `computer_use_reset`，可操作其他应用，工具返回的文字和进度也会发送给模型。窗口选择仅限采集范围。默认禁止全局输入，可显式传入 `--allow-global-input`。默认最多 40 次工具调用。

先打开应用，将示例中的应用名和窗口标题换成本机实际值。语音任务也可使用相同的窗口和执行参数。省略 `--app` 和 `--window` 时，工具只回传文字结果。

1. 模型看到初始画面并返回完整的工具调用。每批调用串行执行。每次派发前，客户端按模型上次收到的画面复查窗口身份和尺寸。
2. 工具执行期间，客户端按 `--fps` 采集指定窗口。每次工具结束立即再读一次，短动作也能捕获终态。连续相同画面会去重，每批只保留最近 4 张变化帧。
3. 本批工具完成后，先回传工具结果，再按时间顺序发送变化帧。文字任务的结果同时携带原任务和工具调用序号，序号只表示调用次数。每张变化帧配合 1.1 秒静音 PCM 形成独立的音频时间段。没有变化时直接用工具回执续答。
4. 模型在下一次响应时判断是否继续操作。采样和工具执行可以并行，正在进行的动作不会因模型看到新帧而中途改向。短于采样间隔的瞬时变化可能遗漏。

画面中的像素位置和窗口引用属于采样会话，工具仍须在自己的会话内重新定位。取消或连接中断时不会自动重放，已派发动作可能产生了效果，重试前应先检查目标状态。

## Python 接口

```python
import asyncio
import os
import sys
import wave
from pathlib import Path

from computer_use_agent.realtime import DashScopeRealtime, run_response
from computer_use_agent.realtime.vision import encode_jpeg


async def main():
    async with DashScopeRealtime(
        workspace_id=os.environ["DASHSCOPE_WORKSPACE_ID"],
        api_key=os.environ["DASHSCOPE_API_KEY"],
    ) as session:
        with wave.open("question.wav", "rb") as wav:
            while pcm := wav.readframes(1600):
                await session.push_audio(pcm)
        await session.push_frame(encode_jpeg(Path("sample.png").read_bytes()))
        await session.commit()
        await run_response(session, on_text=sys.stdout.write)


asyncio.run(main())
```

需要执行期视觉反馈时，从 `computer_use_agent.realtime.vision` 导入 `ActionVision` 和 `FrameSampler`。创建 `vision = ActionVision(FrameSampler(source))`，通过 `await vision.sampler.sample(force=True)` 获取首帧，成功发送后调用 `vision.submitted(frame)`。将 `vision=vision` 和工具回调一起传给 `run_response`。完整示例见 [check_text](../tests/manual/qwen_realtime.py)。

一次连接可连续提交多轮。每轮可以交错调用 `push_audio` 和 `push_frame`。使用 `response()` 直接接收文本增量和最终 `Response`，或通过 `run_response(..., execute=...)` 处理工具调用。执行回调接收 `FunctionCall`，返回字符串。需要取消正在生成的响应时调用 `interrupt()`，结束消费后关闭会话。工具调用未完成、已撤回或标识重复时不执行。

## 验证与指标

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。

```sh
uv run --extra realtime pytest tests/unit_tests/realtime
uv run --no-sync python tests/manual/qwen_realtime.py --text
uv run --no-sync python tests/manual/qwen_realtime.py --help
```

两种真实验证都消耗百炼额度，均使用合成画面，不访问桌面。`--text` 无需音频文件，要求模型调用一次本地工具，识别操作前、操作中和结束时的圆形颜色。工具回执不包含答案。音频验证按 `--help` 中的语句准备 WAV 并传入路径，检查两帧颜色顺序和本地工具回执。

协议依据包括[百炼实时模型接入指南](https://help.aliyun.com/zh/model-studio/realtime)、[客户端事件](https://help.aliyun.com/zh/model-studio/client-events)和[服务端事件](https://help.aliyun.com/zh/model-studio/server-events)。

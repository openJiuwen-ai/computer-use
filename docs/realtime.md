# 用 Qwen Omni Realtime 观察窗口或调用桌面工具

在同一条百炼 WebSocket 连接上分块发送音频和图片，手动提交一轮输入，再接收增量文本和完整的函数调用。默认模型为 `qwen3.8-omni-flash-realtime`，默认地域为北京。普通 `computer-use-agent` 和 SDK 同步接口保持原有行为。

## 运行一次观察

在源码根目录按[构建指南](build-from-source.md)准备 Python 3.12 和平台依赖。在已配置百炼环境变量的终端中执行以下命令。`DASHSCOPE_WORKSPACE_ID` 和 `DASHSCOPE_API_KEY` 必须属于同一地域的业务空间。请通过自己的密钥管理工具注入，勿将密钥放入命令参数或项目文件。

```sh
uv sync --python 3.12 --no-dev --extra realtime
uv run --no-sync computer-use-realtime --audio question.wav --image sample.png --metrics
```

`--audio` 接受 16 kHz 单声道 16 位 PCM WAV，也可用 `--audio -` 从管道接收无文件头的 s16le PCM。读到 EOF 后提交。程序不会自行开启麦克风。可用 `--instructions` 补充会话要求，`--model` 和 `--region` 选择支持该协议的型号和地域。新加坡业务空间使用 `--region ap-southeast-1`。

使用 macOS 指定窗口时，先执行 `uv run --no-sync computer-use-build` 并检查屏幕录制权限。将应用显示名和标题换成实际值。

```sh
uv run --no-sync computer-use-realtime --audio question.wav \
  --app TextEdit --window "Example.txt" --fps 1 --metrics
```

- 默认 `observe` 模式只上传指定输入，不注册桌面工具。语音、图片和说明会发送到百炼并可能计费，请先确认共享范围。
- 发送音频时按需采样，默认最多每秒一帧。采样不排队，去除相同画面。图片按比例转为 JPEG，最长边不超过 1920 像素，短边不超过 1080 像素，Base64 编码后不超过 256 KiB。
- 仅选择一个标题完全匹配的窗口。窗口消失、重名或被替换时终止，不切换到全屏。采样停止后，工具续答依靠文本观察和执行回执。
- 每轮图片前必须先有音频。服务确认提交后才请求模型响应。持续上传不保证模型在生成期间能看见后续变化，也不能从发送帧率推算反应速度。

## 显式启用桌面工具

```sh
uv sync --python 3.12 --no-dev --extra realtime --extra agent
uv run --no-sync computer-use-realtime --audio task.wav --mode execute --max-calls 5 --metrics
```

**仅在受信任的任务和隔离环境中使用执行模式。** 该模式允许模型通过本地 MCP 运行 `computer_use` Python 代码和 `computer_use_reset`，可操作其他应用，工具返回的文字和进度也会发送给模型。窗口选择仅限采集范围。默认禁止全局输入，可显式传入 `--allow-global-input`。默认最多 40 次工具调用。

每批工具请求都在模型完成响应后按顺序执行。共享窗口时，每次执行前复查窗口身份和图像尺寸。画面中的像素位置和窗口引用属于采样会话，工具仍须在自己的会话内重新定位。取消或连接中断时不会自动重放，已派发动作可能产生了效果，重试前应先检查目标状态。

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

一次连接可连续提交多轮。每轮可以交错调用 `push_audio` 和 `push_frame`。使用 `response()` 直接接收文本增量和最终 `Response`，或通过 `run_response(..., execute=...)` 处理工具调用。执行回调接收 `FunctionCall`，返回字符串。需要取消正在生成的响应时调用 `interrupt()`，结束消费后关闭会话。工具调用未完成、已撤回或标识重复时不执行。

## 验证与指标

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。

```sh
uv run --extra realtime pytest tests/unit_tests/realtime
uv run --no-sync python tests/manual/qwen_realtime.py --help
```

真实验证需按 `--help` 中的语句准备语音，再传入 WAV 路径。此测试消耗百炼额度，只发送该段语音和两幅合成圆形图，检查颜色顺序和本地工具回执，不访问桌面。

协议依据包括[百炼实时模型接入指南](https://help.aliyun.com/zh/model-studio/realtime)、[客户端事件](https://help.aliyun.com/zh/model-studio/client-events)和[服务端事件](https://help.aliyun.com/zh/model-studio/server-events)。

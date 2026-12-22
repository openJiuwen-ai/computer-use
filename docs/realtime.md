# 用 Qwen Omni Realtime 观察窗口或调用桌面工具

用文字或语音交代任务。共享 macOS 窗口时，客户端在执行动作期间持续采样，将变化画面和工具回执交给模型判断下一步。整个任务使用同一条百炼 WebSocket 连接。默认模型为 `qwen3.8-omni-flash-realtime`，默认地域为北京。普通 `computer-use-agent` 和 SDK 同步接口保持原有行为。

## Jiuwen CUA 悬浮窗

普通模式使用本机听写，原始音频留在本机。显式使用 `--realtime` 后，可以直接用键盘或麦克风给 **Jiuwen CUA** 交代任务。文字和原始语音都发给百炼 Qwen Omni Realtime，模型回复以文字逐步显示。每次发送开启一次独立会话。

按[在 macOS 上构建](build-from-source/macos.md)准备工具链。先在终端通过密钥管理工具设置北京业务空间的 `DASHSCOPE_API_KEY` 和 `DASHSCOPE_WORKSPACE_ID`，再从源码根目录启动。

```sh
uv sync --python 3.12 --no-dev --extra realtime --extra agent
uv run --no-sync computer-use-build
uv run --no-sync jiuwen-cua --realtime
```

实时模式单独使用上述环境变量，不读取普通模式的模型配置，不与 `--config`、`--text`、`--desktop`、`--case` 或 `--window` 混用。单次实时任务请使用下方 `computer-use-realtime` 命令。

首次启动会用本机 Swift 工具链构建并签名悬浮窗，后续复用缓存。从终端启动可以让 Python 进程负责会话和工具，悬浮窗进程只负责交互和收音。未配置百炼时可打开面板查看配置提示。

1. **选择范围。** 默认只观察，未共享画面。点击“共享窗口”，选择已打开的应用和标题唯一的窗口。选择后仅在执行任务时采样。重新打开列表可取消共享。
2. **文字输入。** 输入任务后点发送按钮或按 `⌘ Return`。例如先选中表格窗口，发送“哪些单元格还没填公式？”。
3. **语音输入。** 点击麦克风，连接成功并获系统授权后开始收音。显示“正在听”时，语音和所选画面就会实时上传至百炼，可能计费。初次使用请允许麦克风访问。面板不保存录音文件。
4. **结束录音。** 默认检测到约 0.2 秒持续发声后，停顿约 1.2 秒会结束录音并请求回复。也可点箭头提前结束。自动模式下 12 秒未检测到说话声会取消。单次录音最长 60 秒。环境噪声或过低音量可能影响判断，可在设置中关闭自动结束。
5. **允许操作。** 需要模型动手时，点“只观察”并确认切换到“操作桌面”。全局键鼠输入需在设置里另行开启。桌面驱动需要相应的辅助功能与屏幕录制权限。**选中窗口只限定画面采样，执行模式可以操作其他应用。** 详见下方桌面工具说明。
6. **停止或纠正。** 点“停止”取消，已上传的输入无法撤回，已派发的动作可能生效。请核对结果，再完整交代新任务。执行期间麦克风已关闭，暂不支持直接说话打断。关闭悬浮窗也会结束当前会话。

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

## 调度与结果核验

文字、WAV、麦克风和窗口画面使用同一实时会话协议。只观察时不会注册桌面工具。启用操作后，实时客户端将已确认的工具调用交给 `ComputerUseAgent.stream` 和 openJiuwen Harness，复用本地 Toolkit、MCP 和原生驱动。工具结果按调用 ID 逐个匹配，整批完成后回传结果和变化帧。模型服务维护本次请求的媒体历史，客户端不会把整段录音或旧画面重复发送。传输中断时不自动重放工具调用。

### 多步任务如何结束

悬浮窗的“操作桌面”和命令行的 `--mode execute` 使用同一套规则。语音和文字任务都适用。即使没有共享窗口，模型也能通过 SDK 读取应用内容并继续操作。“只观察”保持单轮回答。

例如要求“打开日历并创建会议”时，查询到日历已安装只完成了第一步。模型应继续打开应用，缺少会议时间时向你提问。补充信息时请重新描述完整任务，并说明已有进度。每次发送都开启新会话。

- 模型只描述下一步、没有调用工具时，客户端在原会话请求它继续。多步任务合计最多自动纠偏两次。纯文字回复后的纠偏使用原指令和 100 毫秒合成静音，不会重开麦克风或重发录音。新增响应可能产生费用。
- 模型用单独的 `finish_task` 报告结论。该调用由客户端处理，不操作电脑。声称完成时，模型必须引用最近一次工具结果中来自 SDK 的回读原文，或描述最近一次操作后采样的共享窗口画面。客户端校验文字来源或画面是否已提供。目标是否达成由模型判断，界面会展示核对依据。共享窗口可能与实际操作窗口不同，请核对目标。
- 执行结果不确定时，客户端阻止再次派发尚未回读的相同代码，要求先查看结果。不同写法可能产生同一效果，涉及提交、发送或预约时仍需核对。遇到停止、断连或任务上限时，不自动重跑。
- 悬浮窗分别显示“模型核对通过”“待补充信息”“执行受阻”“已回答”或“结果未核实”。“就绪”表示可以接收新任务。命令行遇到缺信息、受阻或未核实时返回退出码 `3`。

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

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。执行模式另报 `outcome` 和 `corrections`。控制调用不占桌面操作名额。

```sh
uv run --extra realtime pytest tests/unit_tests/realtime
uv run --no-sync python tests/manual/qwen_realtime.py --text
uv run --no-sync python tests/manual/qwen_realtime.py --help
```

两种真实验证都消耗百炼额度，均使用合成画面，不访问桌面。`--text` 无需音频文件，要求模型调用一次本地工具，识别操作前、操作中和结束时的圆形颜色。工具回执不包含答案。音频验证按 `--help` 中的语句准备 WAV 并传入路径，检查两帧颜色顺序和本地工具回执。

在 macOS 上还可以单独运行合成音频转换和界面状态测试。这两项测试不录音、不连接百炼。

```sh
work=$(mktemp -d)
panel=computer_use_agent/cli/panel
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" tests/native/live/MicrophoneTests.swift -o "$work/mic"
"$work/mic"
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" "$panel/PanelState.swift" "$panel/LocalDictation.swift" tests/native/realtime/PanelTests.swift -o "$work/panel"
"$work/panel"
```

协议依据包括[百炼实时模型接入指南](https://help.aliyun.com/zh/model-studio/realtime)、[客户端事件](https://help.aliyun.com/zh/model-studio/client-events)和[服务端事件](https://help.aliyun.com/zh/model-studio/server-events)。

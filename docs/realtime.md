# 用实时模型观察窗口或调用桌面工具

Jiuwen CUA 悬浮窗、`computer-use-agent` 和 `computer-use-realtime` 共用 `~/.computer-use/agent/config.yaml`。在悬浮窗中点击顶部模型名，选择普通或实时模型。系统按所选条目的 `protocol` 决定语音和画面的发送方式。

## 在一个文件中配置多个模型

默认读取 `config.yaml`，没有该文件时沿用 `config.json`。可选择 [YAML 示例](examples/models.yaml) 或 [JSON 示例](examples/models.json)。可直接用 `--config` 指向示例文件，或把其中的模型清单写入自己的配置。已有桌面权限、MCP 和路由设置放在顶层。

```sh
uv run --no-sync jiuwen-cua --config docs/examples/models.yaml
uv run --no-sync jiuwen-cua --config docs/examples/models.yaml --model-id voice
uv run --no-sync computer-use-agent --config docs/examples/models.yaml --model-id work
uv run --no-sync computer-use-realtime --config docs/examples/models.yaml --model-id voice --task "你好"
```

| `protocol` | 模式 | 发送给模型的内容 |
| --- | --- | --- |
| `chat_completions` | 普通 | 文字、本机听写终稿、工具观察和截图 |
| `responses` | 普通 | 同上，使用支持 Responses 的 openJiuwen 客户端 |
| `realtime` | 实时 | 文字、检测到人声后的原始语音、主动共享的窗口画面 |

- `models` 的键是本地模型 ID。`provider` 决定服务，`model` 是请求使用的模型名，选填的 `label` 是菜单显示名。多个条目可以使用同一服务。单模型也可以直接在顶层写 `protocol` 和模型字段。
- 悬浮窗按 `--model-id`、`default_model`、清单第一项的顺序选择。`--realtime` 和实时单次任务只选实时模型，`--text` 和普通命令行只选普通模型。默认项类型不符时取首个符合条件的模型。显式指定的 ID 有误、协议不支持或类型不符时会提示。
- 普通模型在各自条目里配置 `api_base` 和 `api_key_env`。后者填环境变量名。清单不会沿用其他服务的 `MODEL_NAME`、`API_BASE` 或 `API_KEY` 覆盖设置。要切换地址和账号，请选择另一个模型 ID。
- 悬浮窗启动时读取清单，修改文件或环境变量后需重启。选中模型只在本地检查配置和依赖，实际请求时才会验证服务端凭据。

## 实时服务和凭据

| `provider` | 默认模型 | 需要设置的环境变量 | 配置示例 |
| --- | --- | --- | --- |
| `dashscope`（默认） | `qwen3.8-omni-flash-realtime` | `DASHSCOPE_WORKSPACE_ID`、`DASHSCOPE_API_KEY` | [百炼配置](examples/realtime-dashscope.json) |
| `openai` | `gpt-realtime` | `OPENAI_REALTIME_API_KEY` | [OpenAI 配置](examples/realtime-openai.json) |

只需配置选中服务的凭据。请用密钥管理工具注入环境变量。实时模型条目使用适配器规定的环境变量和服务地址，不接受密钥、自定义网址或桌面权限。实时模式不会读取普通模式的 `API_KEY`、`OPENAI_API_KEY` 和 `OPENAI_BASE_URL`。可用模型与账号权限有关。共享画面需要模型支持图像输入，操作桌面还需要支持工具调用和结果回传。

百炼默认地域为 `cn-beijing`，新加坡业务空间请将 `region` 改为 `ap-southeast-1`。OpenAI 实时模型不填 `region`。实际支持的模型以账号为准。

## 沿用旧配置

原来的普通单模型 `config.json` 没有 `protocol` 时仍按普通模式加载，保留环境变量覆盖和顶部模式切换。原来的 `realtime.json` 继续识别 `provider`、`model` 和 `region`，默认使用百炼 Qwen Omni。无需重写旧文件。

```sh
uv run --no-sync jiuwen-cua --realtime --realtime-config docs/examples/realtime-openai.json
uv run --no-sync computer-use-realtime --realtime-config docs/examples/realtime-dashscope.json --task "你好"
```

旧实时配置按 `--realtime-config`、`JIUWEN_CUA_REALTIME_CONFIG`、`~/.computer-use/agent/realtime.json` 的顺序选择。使用统一清单时请用 `--config` 和 `--model-id`。实时单次任务还支持 `--provider`、`--model`、`--region` 临时覆盖。切换服务时不会继承原服务的模型和地域。

## Jiuwen CUA 悬浮窗

悬浮窗顶部显示当前模型和模式。普通模式由 macOS 在本机听写，终稿发给当前 Agent 配置的模型。实时模式把文字和检测到人声后的原始语音发给当前实时模型，文字回复逐步显示。两种模式都需要用户主动点麦克风才开始收音。

按[在 macOS 上构建](build-from-source/macos.md)准备工具链。按上表设置所选服务的凭据，再从源码根目录启动。

```sh
uv sync --python 3.12 --no-dev --extra realtime --extra agent
uv run --no-sync computer-use-build
uv run --no-sync jiuwen-cua --realtime
```

`--realtime` 可与统一清单的 `--config` 同用。`--text` 仅用于普通单次任务。

任务空闲且关麦后，点顶部模型名切换。录音、转写、结束后的 5 秒监听和停止清理期间暂时不能切换。检查失败保留原会话和草稿。切换成功后新建会话，只恢复该模型的草稿和听写偏好，不转移历史、录音、窗口选择或实时操作授权。即使两个模型使用相同协议，也执行相同的隔离步骤。

| 启动时的模式 | 普通模式操作范围 | 实时模式初始权限 |
| --- | --- | --- |
| 普通 | 使用通用桌面 Agent 和配置中的权限 | 只观察，未共享窗口 |
| 实时 | 切回时使用内置 MCP，禁用全局键鼠 | 只观察，未共享窗口 |

首次启动会用本机 Swift 工具链构建并签名悬浮窗，后续复用缓存。从终端启动可以让 Python 进程负责会话和工具，悬浮窗进程只负责交互和收音。未配置实时服务时可打开面板查看配置提示。

**本机权限。** 两种模式共用顶部的权限栏。启动时自动检查驱动的辅助功能、屏幕录制和键鼠输入权限，不弹出授权请求。缺少权限时点击「打开授权引导」，按提示为驱动授权。悬浮窗会在接下来约一分钟内定时复查，离开系统设置时也会刷新。检查失败时可点右侧刷新按钮重试。切换模型会保留本机权限状态，授权后仍需按任务选择「只观察」或「操作桌面」。

点击「本机权限」可查看悬浮窗的麦克风和语音识别状态。首次使用语音时再按需授权，已拒绝的权限可从详情页打开系统设置。实时模型接收原始语音，无需本机语音识别权限。文字输入不需要这两项权限。

1. **选择范围。** 默认只观察，未共享画面。点击“共享窗口”，选择已打开的应用和标题唯一的窗口。选择后仅在执行任务时采样。重新打开列表可取消共享。
2. **文字输入。** 输入任务后点发送按钮或按 `⌘ Return`。例如先选中表格窗口，发送“哪些单元格还没填公式？”。
3. **语音输入。** 点击麦克风后会先连接选中的实时服务，获得系统授权后开始收音。显示“等待人声”时只在本机检测，不发送麦克风音频或共享窗口画面。检测到讲话后显示“正在听 · 上传中”，先补发起音缓存，再流式发送原始语音和所选画面，可能计费。面板不保存录音文件。文字任务默认不开麦，执行中可点麦克风开始监听。
4. **发送本句。** 检测到人声后，停顿约 1.2 秒自动提交，也可点箭头提前提交。关闭“停顿后自动发送本句”后用箭头提交。检测前不能强制发送。首句一直未检测到人声时，自动模式等待 12 秒，手动模式等待 60 秒，超时关麦并丢弃缓存。每句最长约 60 秒。
5. **允许操作。** 需要模型动手时，点“只观察”并确认切换到“操作桌面”。全局键鼠输入需在设置里另行开启。桌面驱动需要相应的辅助功能与屏幕录制权限。**选中窗口只限定画面采样，执行模式可以操作其他应用。** 详见下方桌面工具说明。
6. **执行期间追加。** 首句发出后保持监听。每个说完的句子都会自动追加到原任务。在途操作先完成，模型在后续决策时处理补充要求。说“先别提交”无法保证阻止已发出的提交操作。
7. **结果显示后追问。** 已开麦时再听 5 秒。期间可以追问、修改或提出另一件事，这些内容都沿用同一任务上下文。截止前已开口的语句可以说完。新的结果显示后重新计时。静音到期自动关麦，纯文字任务不会自动开麦。
8. **关麦或停止。** 关麦只结束采集。普通模式可单独点“停止任务”，保留开麦状态。按 Esc 可请求取消任务并关麦。已派发的动作可能生效，请先检查结果。

#### 两种模式如何处理补充语音

| 模式 | 输入 | 执行期间和结束后的处理 |
| --- | --- | --- |
| 普通 | 本机听写终稿 | 沿用当前对话，追加文字。中间转写仅供本机显示。关闭连续语音后，单次听写点 ✓ 关麦留稿，点 ↑ 发送并关麦 |
| 实时 | 原始语音 | 本机最多暂存 4 句待发送的补充语音，主连接可接收时按顺序发送。队列满时会提示本句未发送。只观察模式不会注册桌面工具 |

例如，车谱正在筛选“日本产汽车”时说“再加上四缸”，随后看到结果再说“改成美国，保留四缸”。三句都属于同一个任务。客户端按调用 ID 回传已完成的操作，标明尚未派发的步骤。实时执行在结束后有追问时才回传上一轮的完成回执，无追问时不额外请求模型。

**旁人的说话也可能成为任务输入。** 客户端不判断说话者身份或语义，不会把语音单独发给分类模型。说“停止”也作为普通补充交给任务模型，不能代替 Esc。每次补充可能产生模型费用。处理敏感操作时建议关麦或使用普通模式的单次听写。

#### 悬浮窗与后端

Swift 的 `PanelState` 管理输入、模型菜单和监听倒计时。`cli/live.py` 只读取一次面板消息，按生效模式转交给普通模式的 `Session` 或实时模式的 `Stream`。切换时使用新的标识隔离旧回调。每种模式在当前会话内保留任务上下文，两种模式复用 ComputerUseAgent、Harness 和现有桌面工具。实时协议仍由 `RealtimeSession` 定义。

#### 首句与插话检测

- macOS 26 及以上版本优先使用 `SpeechAnalyzer`，搭配 `SpeechDetector(reportResults: true)` 和已安装的中文 `DictationTranscriber`。按 [Apple 的模块说明](https://developer.apple.com/documentation/speech/speechdetector)，检测器需要配合转写模块使用。[检测结果流](https://developer.apple.com/documentation/speech/speechdetector/results)可能只报告错误，因此也使用非空听写结果的音频时间范围判断人声活动。客户端不保存或上传转写文本。
- 系统或构建工具链不支持、缺少中文听写资源或检测器出错时，回退到本机音量检测。持续约 0.2 秒超过阈值即可触发，非人声噪声也可能误触发。不会自动下载语言资源。
- 原生检测有延迟。为保留起音，触发后会将最近最多 3 秒的原始音频（音量检测下约 0.3 秒）连同后续新语音发送给实时模型，可能包含短暂背景音。首句中，若声音前有至少 1.2 秒近乎无声的间隔，缓存只保留该声音前约 0.1 秒及之后的音频。音频仅暂存在内存中。
- 首句和补充语音都持续检测到句尾。原生检测确认约 1.2 秒没有人声时自动提交。系统未提供完整静音区间时，复用普通模式的动态音量阈值，结合最近一次人声的时间判断停顿。轻声续说会推迟提交。关闭自动发送后，停顿不会触发提交，仍可点 ↑ 发送本句。
- 网络短暂变慢时，首句按音频字节数在内存中缓冲，单句上限约 60 秒。结束本句后，已接收的音频按顺序传完再提交。点击停止或按 Esc 可以取消发送。上传超时会明确提示，客户端不会自动重发。

## 运行一次观察

在源码根目录按[构建指南](build-from-source.md)准备 Python 3.12 和平台依赖。在已配置实时模型环境变量的终端中执行以下命令。

```sh
uv sync --python 3.12 --no-dev --extra realtime
uv run --no-sync computer-use-realtime --task "图中选中了哪一项？" --image sample.png --metrics
uv run --no-sync computer-use-realtime --audio question.wav --image sample.png --metrics
```

`--task` 和 `--audio` 二选一。文字任务不会开启麦克风。百炼适配器将任务放入会话指令，用 100 毫秒静音 PCM 提交首轮。OpenAI 适配器直接发送文字消息。文字、音频、图像和工具回执都可能产生费用。

`--audio` 接受 16 kHz 单声道 16 位 PCM WAV，也可用 `--audio -` 从管道接收无文件头的 s16le PCM。读到 EOF 后提交。OpenAI 适配器将输入流转换为 24 kHz，百炼直接使用 16 kHz。可用 `--instructions` 补充会话要求。

使用 macOS 指定窗口时，先执行 `uv run --no-sync computer-use-build` 并检查屏幕录制权限。将应用显示名和标题换成实际值。

```sh
uv run --no-sync computer-use-realtime --audio question.wav \
  --app TextEdit --window "Example.txt" --fps 1 --metrics
```

- 默认 `observe` 模式只上传指定输入，不注册桌面工具。文字观察任务只取首帧。静态图片始终只发送一次。
- 发送音频时按需采样，默认最多每秒一帧。采样不排队，去除相同画面。图片按比例转为 JPEG，最长边不超过 1920 像素，短边不超过 1080 像素，Base64 编码后不超过 256 KiB。
- 仅选择一个标题完全匹配的窗口。窗口消失、重名或被替换时终止，不切换到全屏。
- 百炼在每轮图片前先发送音频。OpenAI 通过用户图像消息发送图片。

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
3. 本批工具完成后，先回传工具结果，再按时间顺序发送变化帧。文字任务在首次语音更新前，结果同时携带原任务和工具调用序号，序号只表示调用次数。百炼适配器为每张变化帧配合 1.1 秒静音 PCM，OpenAI 适配器按序发送图像消息。没有变化时直接用工具回执续答。
4. 模型在下一次响应时判断是否继续操作。采样和工具执行可以并行，正在进行的动作不会因模型看到新帧而中途改向。短于采样间隔的瞬时变化可能遗漏。

画面中的像素位置和窗口引用属于采样会话，工具仍须在自己的会话内重新定位。取消或连接中断时不会自动重放，已派发动作可能产生了效果，重试前应先检查目标状态。

## 调度与结果核验

文字、WAV、麦克风和窗口画面使用同一实时会话协议。只观察时不会注册桌面工具。启用操作后，实时客户端将已确认的工具调用交给 `ComputerUseAgent.stream` 和 openJiuwen Harness，复用本地 Toolkit、MCP 和原生驱动。工具结果按调用 ID 逐个匹配，整批完成后回传结果和变化帧。模型服务维护本次请求的媒体历史，主连接只接收新增语音和变化画面。传输中断时不自动重放工具调用。

### 多步任务如何结束

悬浮窗的“操作桌面”和命令行的 `--mode execute` 使用同一套规则。语音和文字任务都适用。即使没有共享窗口，模型也能通过 SDK 读取应用内容并继续操作。“只观察”只回答问题，不派发桌面动作。

例如要求“打开日历并创建会议”时，查询到日历已安装只完成了第一步。模型应继续打开应用，缺少会议时间时向你提问。如果任务已结束，再次发送会开启新会话，请说明完整任务和已有进度。

- 模型只描述下一步、没有调用工具时，客户端在原会话请求它继续。纯文字回复后的纠偏沿用原指令，不会重开麦克风或重发录音。百炼额外提交 100 毫秒静音，OpenAI 为本次回复补充指令。新增响应可能产生费用。
- 客户端最多连续纠偏两次。成功执行桌面工具并取得 SDK 回读或有效的输入回执后，连续纠偏次数清零。仅打印文字、调用失败或执行结果不确定都不会清零。连续纠偏两次后仍需纠偏时，任务以“结果未核实”结束。
- 模型用单独的 `finish_task` 报告结论。该调用由客户端处理，不操作电脑。声称完成时，模型必须引用最近一次工具结果中来自 SDK 的回读原文，或描述最近一次操作后采样的共享窗口画面。客户端校验文字来源或画面是否已提供。目标是否达成由模型判断，界面会展示核对依据。共享窗口可能与实际操作窗口不同，请核对目标。
- 执行结果不确定时，客户端阻止再次派发尚未回读的相同代码，要求先查看结果。不同写法可能产生同一效果，涉及提交、发送或预约时仍需核对。遇到停止、断连或任务上限时，不自动重跑。
- 悬浮窗分别显示“模型核对通过”“待补充信息”“执行受阻”“已回答”或“结果未核实”。“就绪”表示可以接收新任务。命令行遇到缺信息、受阻或未核实时返回退出码 `3`。

## Python 接口

用 `load_profile()` 读取同一份配置，或通过 `load_profile(path)` 传入其他配置文件。直接使用适配器时，`computer_use_agent.realtime` 提供 `DashScopeRealtime` 和 `OpenAIRealtime`。

```python
import asyncio
import sys
import wave
from pathlib import Path

from computer_use_agent.cli.realtime_config import load_profile
from computer_use_agent.realtime import run_response
from computer_use_agent.realtime.vision import encode_jpeg


async def main():
    async with load_profile().session() as session:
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

### 新增适配器

实现 [RealtimeSession](../computer_use_agent/realtime/session.py) 的输入、提交、流式响应、工具回执、纠偏、取消和关闭方法，并为连接提供异步上下文管理。使用兼容事件协议时，可以复用 [WebSocketSession](../computer_use_agent/realtime/websocket_session.py) 的握手、响应和调用 ID 校验。将构造函数、默认模型和凭据说明注册到 [ADAPTERS](../computer_use_agent/cli/realtime_config.py)。构造时只校验本地参数，在进入异步上下文时才发起连接。

## 验证与指标

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。执行模式另报 `outcome` 和累计纠偏次数 `corrections`，后者可超过两次。控制调用不占桌面操作名额。

```sh
uv run --extra realtime pytest tests/unit_tests/realtime
uv run --no-sync python tests/manual/qwen_realtime.py --text
uv run --no-sync python tests/manual/qwen_realtime.py --help
```

第一条命令运行离线测试，覆盖百炼和 OpenAI 的模拟 WebSocket 服务。`tests/manual/qwen_realtime.py` 是百炼专项脚本，不读取实时配置文件。它的两种真实验证都消耗百炼额度，均使用合成画面，不访问桌面。`--text` 无需音频文件，要求模型调用一次本地工具，识别操作前、操作中和结束时的圆形颜色。工具回执不包含答案。音频验证按 `--help` 中的语句准备 WAV 并传入路径，检查两帧颜色顺序和本地工具回执。

在 macOS 上还可以单独运行合成音频转换、界面状态和权限引导测试。测试不录音，不连接百炼，也不打开系统设置。

```sh
work=$(mktemp -d)
panel=computer_use_agent/cli/panel
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" tests/native/live/MicrophoneTests.swift -o "$work/mic"
"$work/mic"
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" "$panel/PanelState.swift" "$panel/LocalDictation.swift" "$panel/VoiceActivity.swift" tests/native/realtime/PanelTests.swift -o "$work/panel"
"$work/panel"
xcrun swiftc -swift-version 5 "$panel/PanelPermissions.swift" tests/native/realtime/PanelPermissionTests.swift -o "$work/permissions"
"$work/permissions"
```

协议依据包括[百炼实时模型接入指南](https://help.aliyun.com/zh/model-studio/realtime)、[客户端事件](https://help.aliyun.com/zh/model-studio/client-events)和[服务端事件](https://help.aliyun.com/zh/model-studio/server-events)。

OpenAI 适配器参考 [Realtime WebSocket](https://developers.openai.com/api/docs/guides/realtime-websocket/) 和 [Realtime conversations](https://developers.openai.com/api/docs/guides/realtime-conversations/)。

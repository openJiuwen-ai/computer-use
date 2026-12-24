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
| `realtime` | 实时 | 文字、检测到人声后的原始语音、自动跟随或固定共享的窗口画面 |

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

## Qwen 增量执行（实验）

在百炼实时模型条目中设置 `interaction_mode`，或在单次任务中传入 `--interaction-mode`。沿用同一条连接、同一个模型和一个串行执行桌面工具的 Agent，输出为文字。以下命令使用[独立示例](examples/realtime-incremental.yaml)，不会修改普通模式配置。

```sh
uv sync --python 3.12 --extra agent --extra realtime
uv run --no-sync jiuwen-cua --config docs/examples/realtime-incremental.yaml
uv run --no-sync computer-use-realtime --provider dashscope --interaction-mode incremental \
    --audio task.wav --mode observe --metrics
```

| 策略 | 首次决策 | 工具执行中 |
| --- | --- | --- |
| `manual`（默认） | 整句结束 | 本机暂存补充语音和画面，整批回传 |
| `continuous` | 整句结束 | 持续上传，补充语句结束时可发起复核 |
| `incremental` | 累积约 1.5 秒有声输入，或至少 200 毫秒有声输入后停顿约 300 毫秒 | 持续上传，新片段可以触发复核 |

两个实验策略只适用于百炼。首句、插话和追问均用约 100 毫秒的 PCM 块。客户端按音量判断候选时点，请求未结束时合并新候选。当前采用客户端分段提交，首句的音频上传不等首次截图，首次看图决策会等该截图。已提交的音频不重发。句末由面板检测约 1.2 秒静音或手动发送，WAV 用文件末尾。**关闭自动发送仅影响句末，增量策略仍能在说完前派发操作。**

只观察时没有桌面工具。在操作桌面模式下，模型判断当前子指令的对象、参数和授权是否明确，已有授权的提交也可以提前执行。模型应把能分别修改的动作拆成独立调用。半句信息不足时，`update_intent` 的 `WAIT` 保持监听，不占工具或纠偏预算。整句结束仍缺信息时，面板显示待补充。用户正在讲话时不会采纳 `finish_task`。

客户端会按阶段更新可见工具，并在收到响应后独立核对。工具执行期间，模型复核只能用 `update_intent` 或输出文字。`EXTEND` 保留原计划，`REVISE` 只撤销列出的未派发调用。单纯检测到声音不会取消动作。客户端只执行完整响应中已确认的调用，在 MCP 连接锁内再次核对调用 ID。模型可在 `change` 记录本次修改。回执保留实际结果，并附上该调用决策之后最近的意图变更。句末核对只开放桌面调用和 `finish_task`。已发脚本中尚未完成的子操作无法按 ID 拆开撤回。相同脚本的提前写入会保留到本次任务结束，即使脚本中也做了回读。不同写法仍可能重复产生相同效果。

共享窗口默认每秒采样一次，去掉相同的周期帧。遇到积压时仅保留最新的待发周期帧。每次派发结束先排入回执，再重新采集终态。若像素、尺寸和窗口身份与已提交的画面一致，沿用该帧。若有新画面只在工具执行中上传，回执后仍发送终态帧。

百炼实测中，缓冲区已有未提交的媒体时直接插入工具回执，服务端下一轮有时会忽略新画面。持续和增量模式下，如果只有过渡画面及补充静音，客户端会先清除这些未提交的媒体，再发送回执和终态画面。如果有用户语音，则先请求模型复核新输入，紧接着发送回执，下一轮再结合回执行动。复核期间不派发新的桌面调用。补充静音和额外复核可能增加费用。出现断连或用户停止时不会自动重连重放。任务结束后，有开麦的面板继续保留 5 秒追问窗口。

`--metrics` 的 `timeline` 记录音频边界、响应请求、首个输出事件、响应完成、撤销数、派发和回执。时间相对首段音频或文字输入。`first_dispatch_ms` 包括只读工具，`first_effect_ms` 是收到第一份已派发或已核实的输入回执的时间。`uploaded_audio_ms` 包含百炼要求的静音。服务接受音视频、工具回执前产生有效决策、真实桌面提前执行需要分别验证。参见[协议与桌面对照实验](../tests/manual/live/REALTIME.md)。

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

**开启新会话。** 点顶部「新会话」或在悬浮窗内按 `⌘ N`，看到「新会话已就绪」即可输入下一项任务。普通模式会更换 Agent 和对话。实时模式在等待追问且没有未处理的语音时可提前关麦并结束旧连接，下次发送时才会连接模型。实时任务已结束时，旧连接已经关闭。新会话不带入旧对话，保留当前模型、未发送的草稿、共享窗口选择和操作权限。执行或录音中请先停止或等待结束。

回复右侧「更多」里的「清除本次显示」只隐藏结果。两种操作都不会撤销已派发的桌面操作，也不会删除诊断日志。

任务空闲且关麦后，点顶部模型名切换。录音、转写、结束后的 5 秒监听和停止清理期间暂时不能切换。检查失败保留原会话和草稿。切换成功后新建会话，恢复该模型的草稿和听写偏好，清除窗口选择和全局键鼠授权。进入实时模式时使用下表中的初始权限。即使两个模型使用相同协议，也执行相同的隔离步骤。

| 启动时的模式 | 普通模式操作范围 | 实时模式初始权限 |
| --- | --- | --- |
| 普通 | 使用通用桌面 Agent 和配置中的权限 | 操作桌面，全局键鼠关闭，默认自动跟随 |
| 实时 | 切回时使用内置 MCP，禁用全局键鼠 | 操作桌面，全局键鼠关闭，默认自动跟随 |

首次启动会用本机 Swift 工具链构建并签名悬浮窗，后续复用缓存。从终端启动可以让 Python 进程负责会话和工具，悬浮窗进程只负责交互和收音。未配置实时服务时可打开面板查看配置提示。

**本机权限。** 两种模式共用顶部的权限栏。启动时自动检查驱动的辅助功能、屏幕录制和键鼠输入权限，不弹出授权请求。缺少权限时点击「打开授权引导」，按提示为驱动授权。悬浮窗会在接下来约一分钟内定时复查，离开系统设置时也会刷新。检查失败时可点右侧刷新按钮重试。切换模型会保留本机权限状态。仅允许观察的启动环境始终为「只观察」，无法在面板中开启桌面操作。

点击「本机权限」可查看悬浮窗的麦克风和语音识别状态。首次使用语音时再按需授权，已拒绝的权限可从详情页打开系统设置。实时模型接收原始语音，无需本机语音识别权限。文字输入不需要这两项权限。

1. **选择范围。** 实时面板默认允许操作桌面并自动跟随。发送任务时，先上传任务开始时的前台窗口画面，随后跟随 Agent 实际定位的目标。点击「自动跟随」可固定一个标题唯一的窗口，或点「关闭画面」。关闭画面后工具仍会向模型回传文字。切换到只观察会停用自动跟随，仍可主动共享单个窗口。
2. **文字输入。** 输入任务后点发送按钮或按 `⌘ Return`。例如先选中表格窗口，发送“哪些单元格还没填公式？”。
3. **语音输入。** 点击麦克风后会先连接选中的实时服务，获得系统授权后开始收音。显示“等待人声”时只在本机检测，不发送麦克风音频或共享窗口画面。检测到讲话后显示“正在听 · 上传中”，先补发起音缓存，再流式发送原始语音和所选画面，可能计费。面板不保存录音文件。文字任务默认不开麦，执行中可点麦克风开始监听。
4. **发送本句。** 检测到人声后，停顿约 1.2 秒自动提交，也可点箭头提前提交。关闭“停顿后自动发送本句”后用箭头提交。检测前不能强制发送。首句一直未检测到人声时，自动模式等待 12 秒，手动模式等待 60 秒，超时关麦并丢弃缓存。每句最长约 60 秒。
5. **控制操作权限。** 如只需回答问题，发送前点“操作桌面”切换到“只观察”。再次开启时需确认。全局键鼠输入需在设置里另行开启。桌面驱动需要相应的辅助功能与屏幕录制权限。**选中窗口只限定画面采样，执行模式可以操作其他应用。** 详见下方桌面工具说明。
6. **执行期间追加。** 首句发出后保持监听。默认策略在句末追加语音并等待在途操作结束，增量策略在说话期间也能处理明确的修改。说“先别提交”无法保证阻止已发出的提交操作。
7. **结果显示后追问。** 已开麦时再听 5 秒。期间可以追问、修改或提出另一件事，这些内容都沿用同一任务上下文。截止前已开口的语句可以说完。新的结果显示后重新计时。静音到期自动关麦，纯文字任务不会自动开麦。
8. **关麦或停止。** 关麦只结束采集。普通模式可单独点“停止任务”，保留开麦状态。按 Esc 可请求取消任务并关麦。已派发的动作可能生效，请先检查结果。

#### 两种模式如何处理补充语音

| 模式 | 输入 | 执行期间和结束后的处理 |
| --- | --- | --- |
| 普通 | 本机听写终稿 | 沿用当前对话，追加文字。中间转写仅供本机显示。关闭连续语音后，单次听写点 ✓ 关麦留稿，点 ↑ 发送并关麦 |
| 实时 · 持续或增量 | 原始语音 | 即时排入同一连接，积压超过队列容量会停止任务并提示 |
| 实时 · 默认 | 原始语音 | 本机最多暂存 4 句待发送的补充语音，主连接可接收时按顺序发送。队列满时会提示本句未发送。只观察模式不会注册桌面工具 |

例如，车谱正在筛选“日本产汽车”时说“再加上四缸”，随后看到结果再说“改成美国，保留四缸”。三句都属于同一个任务。客户端按调用 ID 回传已完成的操作，标明尚未派发的步骤。默认策略在追问时才回传上一轮的完成回执。持续和增量策略在完成时排入回执，按上述媒体提交顺序发送。

**旁人的说话也可能成为任务输入。** 客户端不判断说话者身份或语义，不会把语音单独发给分类模型。说“停止”也作为普通补充交给任务模型，不能代替 Esc。每次补充可能产生模型费用。处理敏感操作时建议关麦或使用普通模式的单次听写。

#### 悬浮窗与后端

Swift 的 `PanelState` 管理输入、模型菜单和监听倒计时。`cli/live.py` 只读取一次面板消息，按生效模式转交给普通模式的 `Session` 或实时模式的 `Stream`。切换时使用新的标识隔离旧回调。每种模式在当前会话内保留任务上下文，两种模式复用 ComputerUseAgent、Harness 和现有桌面工具。`RealtimeSession` 定义基本协议，`StreamingSession` 增加独立收发、媒体分段和逐项回执。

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
- 首次选择一个标题完全匹配的窗口，同名时请先区分窗口。随后按原应用和窗口引用采集，网页导航或文档改名可以继续。原窗口消失或被替换时终止，不切换到全屏。实时采样器自行调度图像读取，每次取图不再额外启动一条自动视频流。
- 百炼在每轮图片前先发送音频。OpenAI 通过用户图像消息发送图片。

## 显式启用桌面工具

```sh
uv sync --python 3.12 --no-dev --extra realtime --extra agent
uv run --no-sync computer-use-realtime --task "用计算器计算 37 乘 8，核对显示的结果" \
  --app "计算器" --window "计算器" --mode execute --fps 1 --max-calls 5 --metrics
```

**仅在受信任的任务和隔离环境中使用执行模式。** 该模式允许模型通过本地 MCP 运行 `computer_use` Python 代码和 `computer_use_reset`，可操作其他应用，工具返回的文字和进度也会发送给模型。窗口选择仅限采集范围。默认禁止全局输入，可显式传入 `--allow-global-input`。实时模式默认不限制桌面工具调用次数。需要限制时，在实时模型条目中设置正整数 `max_calls`，例如 `max_calls: 20`。命令行的 `--max-calls` 优先于配置。停止、授权、重复操作防护、完成核验和服务端限制仍然生效。

先打开应用，将示例中的应用名和窗口标题换成本机实际值。语音任务也可使用相同的窗口和执行参数。省略 `--app` 和 `--window` 时，工具只回传文字结果。

以下是默认策略的执行顺序。持续和增量策略见上方的 Qwen 增量执行。

1. 模型看到初始画面并返回完整的工具调用。每批调用串行执行。每次派发前，客户端按模型上次收到的画面复查窗口身份和尺寸。
2. 工具执行期间，客户端按 `--fps` 采集指定窗口。每次工具结束立即再读一次，短动作也能捕获终态。连续相同画面会去重，每批只保留最近 4 张变化帧。
3. 本批工具完成后，先回传工具结果，再按时间顺序发送变化帧。文字任务在首次语音更新前，结果同时携带原任务和工具调用序号，序号只表示调用次数。百炼适配器为每张变化帧配合 1.1 秒静音 PCM，OpenAI 适配器按序发送图像消息。没有变化时直接用工具回执续答。
4. 模型在下一次响应时判断是否继续操作。采样和工具执行可以并行，正在进行的动作不会因模型看到新帧而中途改向。短于采样间隔的瞬时变化可能遗漏。

画面中的像素位置和窗口引用属于采样会话，工具仍须在自己的会话内重新定位。取消或连接中断时不会自动重放，已派发动作可能产生了效果，重试前应先检查目标状态。

## 调度与结果核验

文字、WAV、麦克风和窗口画面使用同一实时会话协议。只观察时不会注册桌面工具。启用操作后，实时客户端将已确认的工具调用交给 `ComputerUseAgent.stream` 和 openJiuwen Harness，复用本地 Toolkit、MCP 和原生驱动。工具结果按调用 ID 逐个匹配，按所选策略回传结果和变化帧。模型服务维护本次请求的媒体历史，主连接只接收新增语音和变化画面。传输中断时不自动重放工具调用。

### 多步任务如何结束

悬浮窗的“操作桌面”和命令行的 `--mode execute` 使用同一套规则。语音和文字任务都适用。即使没有共享窗口，模型也能通过 SDK 读取应用内容并继续操作。“只观察”只回答问题，不派发桌面动作。

例如要求“打开日历并创建会议”时，查询到日历已安装只完成了第一步。模型应继续打开应用，缺少会议时间时向你提问。如果任务已结束，再次发送会开启新会话，请说明完整任务和已有进度。

- 完整语句结束后，模型只描述下一步、没有调用工具时，客户端在原会话请求它继续。多步任务合计最多自动纠偏两次。纯文字回复后的纠偏沿用原指令，不会重开麦克风或重发录音。百炼额外提交 100 毫秒静音，OpenAI 为本次回复补充指令。新增响应可能产生费用。
- 模型用单独的 `finish_task` 报告结论。该调用由客户端处理，不操作电脑。声称完成时，模型必须引用最近一次工具结果中来自 SDK 的回读原文，或描述最近一次操作后采样的共享窗口画面。客户端校验文字来源或画面是否已提供。目标是否达成由模型判断，界面会展示核对依据。共享窗口可能与实际操作窗口不同，请核对目标。
- 应用启动、数据写入和业务字段分别核对。标题里的文字不能证明对应字段已经设置。缺少日期、目标或授权时用 `needs_input` 提问。只有部分结果可核实时用 `partial`，同时提交核验依据和 `remaining` 待核实项。面板保留已核实与已派发的回执。桌面查询未派发时，也不能改用普通问答 `answered` 绕过核验。
- 执行结果不确定时，客户端阻止再次派发尚未回读的相同代码，要求先查看结果。不同写法可能产生同一效果，涉及提交、发送或预约时仍需核对。遇到停止、断连或任务上限时，不自动重跑。
- 悬浮窗分别显示“模型核对通过”“部分完成”“待补充信息”“执行受阻”“已回答”或“结果未核实”。“就绪”表示可以接收新任务。命令行遇到部分完成、缺信息、受阻或未核实时返回退出码 `3`。

### 实时上下文和诊断

连续、增量模式采用精简的桌面工具说明。共享窗口时，模型优先看最新画面，再从 SDK 文字中确认目标、控件编号和状态。实时面板会显示等待首帧、已发送的帧数及采集失败状态。未共享时模型只能依靠工具文字和主动提供的输入。句末如果模型仍沿用半句的等待决定，客户端会在同一连接内提示一次语音已经结束，请模型复核剩余步骤。重复等待将返回待补充状态。

**看清小字。** 连续和增量模式下启用桌面操作后，模型可以单独调用 `inspect_region`。它用上次决策所见完整窗口的原图裁出局部，按同样的图像上限发送。矩形为从左上角起算的千分比坐标 `[左, 上, 右, 下]`。两次桌面工具派发之间最多尝试两次。未共享、混合调用或画面已更新时不发送裁剪图。放大不改变桌面操作目标，也不产生新的操作后核验证据。发送局部图会增加图像和配套静音用量，时间线以 `detail` 标出。

**定位和核对。** 优先使用界面上的控件、链接和搜索结果。不要从追踪链接或编号拼装目标地址。可见文字有时只属于控件的值，按名称找不到时应核对元素编号和可操作的父控件。必要时可用 `app.read(window=w, view="both", visual="always")` 获取本机 OCR 标签和视觉引用。面板优先独立采集窗口。固定共享时只跟踪同一窗口，关闭画面时不会通过工具回执补发截图。

**自动跟随的范围。** macOS 面板记录最近确认的外部前台窗口。面板取得焦点时只复查原应用实例和同一原生窗口号，读取暂时失败时短暂重试。文字任务在连接前采集首帧。开麦只绑定窗口，检测到人声后重验身份并开始采集。没有可信目标时不扩大到全屏，不借用同名窗口，也不跟随用户随后切换的应用。

工具和面板的 SDK 会话各自分配编号。工具将 SDK 明确观察的窗口与本次窗口目录核对，通过本机进程和窗口号关联采样器。即使无障碍树缺失或标题改变，只要能确认唯一的物理窗口，仍可恢复图像。单独列窗、脚本打印或启动回执不能触发切换。使用旧驱动时，无法核对面板指定的原生身份会导致首帧缺失，请同步更新驱动。缺少原生编号的工具观察仍可通过唯一目录标题关联。

**采集失败时。** 面板提示首次失败原因，实际上传恢复后再显示恢复状态。脱敏诊断中的 `initial_vision_error` 和 `vision_recoveries` 分别记录首帧前的首次失败分类和恢复次数。在自动跟随模式中，若独立采样器无法取图，可使用本次工具回执中的已核实窗口截图。只接受同一次观察、同一目标及其已确认附属窗口的画面，核对图片标识、位置和摘要。不会发送其他窗口合成图、脚本打印的图片或之前工具的旧图。面板会标出「工具截图」。如果窗口从系统可见列表消失，请将它恢复到当前桌面。没有可信画面时，模型仍可继续读取 SDK 文字。

**按画面和任务选择文字。** 共享窗口目录及能与共享画面对应的窗口观察每次最多回传 3,600 字符。未共享、其他窗口或不能确认范围时最多 8,000 字符。成功调用按服务端最近一次请求的输入 Token 调整预算，达到 32,000 时保留四分之三，达到 64,000 时保留一半。未报告用量时沿用原上限。这两档用于控制后续输入量，不能据此推算模型窗口剩余容量。

超出预算时按任务、最近的语音更新和操作标题选取相关内容，按原顺序保留控件与相邻值、选中状态、操作编号、OCR 引用和错误，优先为命中不同任务词的可操作控件保留位置，精简重复行和长链接。完整观察仍可在工具会话中按需检索。文字核验只接受回传的 SDK 原文，截断行、脚本打印和节选提示不作为完成证据。执行进度和可能生效的操作另行保留，正文上限不限制完整回执大小。

**脚本与失败恢复。** 实时桌面工具在派发前对 Python 语法树做静态检查。支持公开 SDK 和常用的内存数据处理，拦截直接启动外部程序、访问文件或网络、动态执行等调用。被拒绝的脚本不计入派发额度。这项检查不能提供 Python 沙箱隔离。普通 MCP 使用方式保持不变。

导入、应用未匹配、变量未绑定、应用启动、窗口查找、引用过期等错误会附带相应 SDK 用法。当相同脚本连续两次以相同错误和目标明确失败，且没有派发回执或可能生效的操作时，原样重试会收到未派发提示。模型可以重新观察、更换操作或报告受阻。已派发、部分生效或效果不确定时，仍需先核对实际结果。

使用 `--metrics` 时，`tool_source_chars` 和 `tool_sent_chars` 统计执行器整理前后的工具正文字符数。`tool_sent_bytes` 统计执行器生成的 JSON 回执字节数，不含运行时追加的意图变更和 WebSocket 封装。`tool_context_reductions` 统计正文缩减次数，`tool_image_frames` 统计连续、增量模式中回执后实际上传的终态帧。服务端每轮上报的输入 Token 记在时间线的 `response_done`，`last_input_tokens` 和 `peak_input_tokens` 分别是最后一轮和已知单轮最高值。

`input_tokens` 为各轮输入之和，不能当作当前上下文占用。由服务端维护历史的实时会话关闭 Harness 本地自动摘要，避免摘要任务取走下一条实时决策。普通模型和宿主自行管理历史的会话保持原策略。

**任务诊断。** 面板显示最近成功的读取或操作、失败调用序号、已知原因和执行回执。无写入回执时仍应以实际桌面为准。面板任务正常结束或取消时，会在下面的诊断目录保留最近 128 份 `session-*.jsonl` 摘要。按时间、`outcome` 和 `failure_kind` 区分受阻、未核实、已停止和服务异常。`vision_mode`、`vision_state`、`frames_sent`、`detail_frames` 分别记录采样方式、最后状态、发送帧数和放大帧数。自动跟随中如有采集失败，`last_vision_error` 保留最近一次失败类别，后续恢复以状态和帧数为准。`requests_with_frame` 统计持续和增量模式下有可用画面的推理请求数。服务端有上报时，`last_video_tokens` 和 `peak_video_tokens` 分别记录末轮和单轮最高视频输入 Token，可能包含之前的画面。持续和增量模式的本地 `--metrics` 时间线还会在 `response_done` 记录当轮 `video_tokens`。帧数只代表客户端已发送，视频 Token 只代表服务端计量，判断模型是否正确读图仍需独立核验。摘要不保存窗口名称、画面、语音或模型回答。

`frames_by_source` 区分实时采样（`live`）、本次工具截图（`fallback`）、裁剪（`detail`）及静态图（`static`）。`capture_failures` 按阶段、异常类别和原因汇总。最近 64 次请求存于 `vision_requests`，包含发起推理时的可用画面、是否有新图、图片来源、是否收到完整响应及该轮视频用量。无计量时 `video_tokens` 为 `null`。未变化的画面可复用。仅上传后又清空的帧不计为该轮新图。

运行时异常会在面板和命令行提示诊断号。按诊断号查找 `~/.computer-use/logs/realtime/failure-*-<诊断号>.jsonl`，设置 `COMPUTER_USE_LOG_DIR` 时在该目录的 `realtime/` 下查找。每次失败保留一条记录，最近 128 份可查。记录包含阶段、已知错误码和统计数字，无异常原文、密钥、工具脚本、用户输入或音视频。该约束仅针对新增诊断文件，SDK 操作轨迹按原设置记录。主动停止不记为异常。遇到中断时先确认已派发操作的实际效果。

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

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。执行模式另报 `outcome` 和 `corrections`。控制调用不占桌面操作名额。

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

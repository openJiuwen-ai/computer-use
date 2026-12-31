# 用实时模型观察窗口或调用桌面工具

传统 Agent 悬浮窗、`computer-use-agent` 和 `computer-use-realtime` 共用 `~/.computer-use/agent/config.yaml` 顶层的 `models`。系统按所选模型的 `protocol` 决定语音和画面的发送方式。

[独立桌面助手](../computer_use_agent/async_agent/README.md#桌面助手)和传统面板共用模型及其密钥引用，桌面操作权限各自生效。在桌面助手中，点击底栏模型名，选择「添加模型 → Realtime」，填写连接信息后点击「保存配置」。在「管理模型」中点实时模型的「设为默认」，下次启动时会自动选用该模型，当前会话保持不变。

前台和后台均可从模型列表中选用实时模型。前台可置前目标窗口并使用全局键鼠，后台关闭全局键鼠并定向操作应用。空闲且关麦后可直接切换执行方式，下一次任务按所选方式执行。

## 在悬浮窗中配置模型

使用传统面板时，安装完整的 `live` 依赖后运行 `uv run --no-sync openjiuwen-cua --legacy`。尚未配置模型时，悬浮窗会打开「配置首个模型」。已有模型时，空闲且关麦后在正式版打开「更多操作 → 模型」，或在开发版点击模型名，选择「添加模型」。

1. 选择服务商和协议，填写服务地址（Base URL）、模型名和所需的 API Key。别名选填。普通模式使用 Chat Completions 或 Responses，实时模式使用 Realtime，可选 OpenAI 或百炼。
2. 可点「测试连接」。普通模式用生成的纯色图片和文字检查流式回复。实时模式建立 WebSocket 连接，等待服务确认会话配置。测试不采集桌面或麦克风，也不保存设置，可能产生服务费用。
3. 点击「保存并使用」开启新会话。首个模型自动成为默认模型。随后可在「管理模型」中编辑模型、删除非当前模型，或点「设为默认」指定下次启动项。

悬浮窗将新填的 API Key 存入系统凭据库，配置文件只记录对应的 `api_key_ref`。编辑同一服务时，密钥留空可沿用原值。更改服务地址后，请重新输入密钥或勾选「清除已存密钥」。

## 在一个文件中配置多个模型

默认读取 `config.yaml`，没有该文件时沿用 `config.json`。可选择 [YAML 示例](examples/models.yaml) 或 [JSON 示例](examples/models.json)。悬浮窗会将改动写入 `--config` 指定的文件，建议先将示例复制到自己的配置目录再编辑。桌面权限、MCP 和路由设置放在顶层。

```sh
uv run --no-sync openjiuwen-cua --config docs/examples/models.yaml
uv run --no-sync openjiuwen-cua --config docs/examples/models.yaml --model-id voice
uv run --no-sync computer-use-agent --config docs/examples/models.yaml --model-id work
uv run --no-sync computer-use-realtime --config docs/examples/models.yaml --model-id voice --task "你好"
```

| `protocol` | 模式 | 发送给模型的内容 |
| --- | --- | --- |
| `chat_completions` | 普通 | 文字、本机听写分句、更正和终稿、工具观察和截图 |
| `responses` | 普通 | 同上，使用支持 Responses 的 openJiuwen 客户端 |
| `realtime` | 实时 | 文字、检测到人声后的原始语音、悬浮窗自动跟随的画面或命令行指定的窗口画面 |

- `models` 的键是本地模型 ID。`provider` 决定服务，`model` 是请求使用的模型名，选填的 `label` 是菜单显示名。多个条目可以使用同一服务。单模型也可以直接在顶层写 `protocol` 和模型字段。
- 悬浮窗按 `--model-id`、`default_model`、清单第一项的顺序选择。`--realtime` 和实时单次任务只选实时模型，`--text` 和普通命令行只选普通模型。默认项类型不符时取首个符合条件的模型。显式指定的 ID 有误、协议不支持或类型不符时会提示。
- 普通模型用 `api_base` 指定 HTTP 或 HTTPS 服务地址。普通和实时模型都可用 `api_key_env` 指定提供密钥的环境变量名。每个模型使用一种密钥来源。清单不会沿用其他服务的 `MODEL_NAME`、`API_BASE` 或 `API_KEY` 覆盖设置。
- 悬浮窗内保存后可直接使用。手动修改文件或环境变量后需重启。切换模型时只检查本地配置和依赖，可在编辑页使用「测试连接」验证服务端凭据。

## 实时服务和凭据

| `provider` | 默认模型 | 使用默认地址时可用的环境变量 | 配置示例 |
| --- | --- | --- | --- |
| `dashscope`（默认） | `qwen3.8-omni-flash-realtime` | `DASHSCOPE_WORKSPACE_ID`、`DASHSCOPE_API_KEY` | [百炼配置](examples/realtime-dashscope.json) |
| `openai` | `gpt-realtime` | `OPENAI_REALTIME_API_KEY` | [OpenAI 配置](examples/realtime-openai.json) |

OpenAI 默认地址为 `wss://api.openai.com/v1/realtime`。百炼可通过工作空间 ID（`workspace_id`）和地域（`region`）生成地址，北京为 `cn-beijing`，新加坡为 `ap-southeast-1`。OpenAI 省略这两个字段。

两个服务都可用 `api_base` 指定完整的 `wss://` 地址，本机回环服务也支持 `ws://`。地址只填到路径，客户端自动添加模型参数。显式填写远程地址时，请在悬浮窗中保存该模型的 API Key，或在模型清单中指定 `api_key_env`。共享画面需要模型支持图像输入，操作桌面还需要支持工具调用和结果回传。

## 实时任务何时开始执行

悬浮窗和 CLI 通过同一个 [RealtimeRuntime](../computer_use_agent/realtime/runtime.py) 收发音视频和模型决策。每次任务使用一个模型和一条连接。开启桌面操作后，原有 CUA 智能体和 Harness 串行调度桌面工具。输出为文字。

**配置迁移**　请从 YAML 模型条目或旧 JSON 文件中删除 `interaction_mode`，从命令中删除 `--interaction-mode` 及其值。旧的 `manual`、`continuous`、`incremental` 都无需替代字段。保留旧字段会收到迁移提示。原先选择整句执行的用户请留意，**启用桌面操作后，Qwen 可能在用户说完前执行已明确授权的操作，包括提交。** 如果只需要回答问题，请选「只观察」。

以下命令使用[单模型示例](examples/realtime-incremental.yaml)。

```sh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync openjiuwen-cua --config docs/examples/realtime-incremental.yaml
uv run --no-sync computer-use-realtime --provider dashscope --audio task.wav --mode observe --metrics
```

| 适配器 | 请求推理的时机 | 桌面工具执行期间 |
| --- | --- | --- |
| 百炼 Qwen | 约 1.5 秒新增有声输入，或至少 200 毫秒有声输入后停顿约 300 毫秒，也在句末核对 | 继续接收音视频，可在回执前复核改口 |
| OpenAI | 句末且当前工具已结算 | 持续接收语音，本地暂存最近 4 张变化帧，按工具回执、画面和语音提交的顺序准备下轮请求 |

首句、插话和追问使用约 100 毫秒的 PCM 块。请求未结束时合并候选点。上一句尚未提交时，下一句在有界队列中等待，避免撤回新语音时清掉前一句。首句的音频上传不等首次截图，首次看图决策会等该截图。已提交的音频不重发。句末由面板检测约 1.2 秒静音或手动发送，WAV 用文件末尾。

只观察时没有桌面工具。在操作桌面模式下，模型判断当前子指令的对象、参数和授权是否明确，已有授权的提交也可以提前执行。模型应把能分别修改的动作拆成独立调用。半句信息不足时，`update_intent` 的 `WAIT` 保持监听，不占工具或纠偏预算。整句结束仍缺信息时，面板显示待补充。用户正在讲话时不会采纳 `finish_task`。

Qwen 适配器按阶段更新可见工具，并在收到响应后独立核对。工具执行期间，模型复核只能用 `update_intent` 或输出文字。`EXTEND` 保留原计划，`REVISE` 只撤销列出的未派发调用。单纯检测到声音不会取消动作。客户端只执行完整响应中已确认的调用，在 MCP 连接锁内再次核对调用 ID。模型可在 `change` 记录本次修改。回执保留实际结果，并附上该调用决策之后最近的意图变更。句末核对只开放桌面调用和 `finish_task`。已发脚本中尚未完成的子操作无法按 ID 拆开撤回。相同脚本的提前写入会保留到本次任务结束，即使脚本中也做了回读。不同写法仍可能重复产生相同效果。

共享窗口默认每秒采样一次，去掉相同的周期帧。遇到积压时仅保留最新的待发周期帧。每次派发结束先排入回执，再重新采集终态。若像素、尺寸和窗口身份与已提交的画面一致，沿用该帧。若有新画面只在工具执行中上传，回执后仍发送终态帧。

百炼实测中，缓冲区已有未提交的媒体时直接插入工具回执，服务端下一轮有时会忽略新画面。如果只有过渡画面及补充静音，客户端会先清除这些未提交的媒体，再发送回执和终态画面。如果有用户语音，则先请求模型复核新输入，紧接着发送回执，下一轮再结合回执行动。复核期间不派发新的桌面调用。补充静音和额外复核可能增加费用。出现断连或用户停止时不会自动重连重放。任务结束后，有开麦的面板继续保留 5 秒追问窗口。

`--metrics` 的 `timeline` 记录音频边界、响应请求、首个输出事件、响应完成、撤销数、派发和回执。时间相对首段音频或文字输入。`first_dispatch_ms` 包括只读工具，`first_effect_ms` 是收到第一份已派发或已核实的输入回执的时间。`uploaded_audio_ms` 包含百炼要求的静音。服务接受音视频、工具回执前产生有效决策、真实桌面提前执行需要分别验证。

## 沿用旧配置

原来的普通单模型 `config.json` 没有 `protocol` 时仍按普通模式加载，保留环境变量覆盖和模型菜单切换。原来的 `realtime.json` 继续识别 `provider`、`model` 和 `region`，默认使用百炼 Qwen Omni。无需重写旧文件。

```sh
uv run --no-sync openjiuwen-cua --realtime --realtime-config docs/examples/realtime-openai.json
uv run --no-sync computer-use-realtime --realtime-config docs/examples/realtime-dashscope.json --task "你好"
```

旧实时配置按 `--realtime-config`、`JIUWEN_CUA_REALTIME_CONFIG`、`~/.computer-use/agent/realtime.json` 的顺序选择。使用统一清单时请用 `--config` 和 `--model-id`。实时单次任务还支持 `--provider`、`--model`、`--region` 临时覆盖。切换服务时不会继承原服务的模型和地域。

## openJiuwen CUA 悬浮窗

macOS、Windows、Linux 共用 Electron + TypeScript 界面，Python 保留模型连接、凭据和桌面工具。先按[构建指南](build-from-source.md)准备平台依赖，安装 Node.js 22.12+ 和 npm。首次启动按锁文件构建，后续复用 `~/.computer-use/desktop/` 下的缓存。macOS 13+ 还会用 Xcode 命令行工具构建签名的原生组件。

```sh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync computer-use-build
uv run --no-sync openjiuwen-cua --legacy
```

| 正式版 · `openjiuwen-cua --legacy` | 开发版 · `openjiuwen-cua --legacy --dev` |
| --- | --- |
| ![正式版输入框和麦克风](assets/jiuwen-cua-release.png) | ![开发版模型、权限和调试入口](assets/jiuwen-cua-dev.png) |

上图为 macOS 测试窗口，使用本地测试模型和模拟权限状态。

- 默认正式版。添加 `--dev` 打开开发版。已配置实时模型后，可加 `--realtime` 直接进入实时模式。可组合 `--config`、`--model-id`。单次普通文字任务仍用 `--text`。
- 正式版执行时保留输入框，发送按钮变为停止按钮。可编辑下一条草稿，回车不会打断当前任务。macOS 和 Windows 开麦时用声波表示收音。开麦或执行时隐藏输入提示。执行中显示已提交的任务和当前步骤，不回显尚未提交的听写文字。需要补充信息时，在输入框下方显示追问。任务未完成、受阻或结果未核实时，也在输入框附近显示该状态和已提交的任务。权限信息可在「更多操作」中查看。语音上传过程、窗口来源和调试信息保持隐藏。
- 开发版可查看听写文字和执行步骤，「调试」提供轨迹、事件、音视频、会话和耗时五个页签。点击耗时瀑布图中已完成的步骤可查看对应轮次的轨迹。轨迹只展示实际收到的公开输出、调用参数和对应回执，省略二进制附件，不为显示另行请求模型。轨迹可能含敏感信息，复制前请检查。
- 模型菜单优先显示配置的 `label`，缺省时显示 `model`。空闲且关麦后可切换，失败时保留原会话，成功后恢复该模型的草稿并开启新会话。也可选择「新会话」或按 ⌘N / Ctrl+N。双击标题收起或展开，关闭窗口会请求停止任务。
- 在「本机权限」查看实际驱动状态并重新检查。macOS 可打开授权引导。Windows 普通模式支持本机听写，实时模式支持原声输入。Linux 提供文字输入并沿用 SDK 的 X11 与 Wayland 能力，X11 可选装 `xprop` 辅助前台定位。Wayland 仅使用已有的无障碍能力。
- 桌面助手的前台模式使用桌面截图、无障碍信息和前台短指令。后台模式和传统面板自动跟随目标窗口，发送任务时先尝试采集前台窗口，随后跟随工具明确定位的目标。窗口范围只限制画面采样，工具仍可操作其他应用。传统面板读取统一配置顶层的 `allow_global_input: true` 来授权实时全局输入。从传统面板的实时入口切回普通模式时使用内置 MCP 并禁用全局输入。仅需观察时可用下文的单次命令。

### 本机听写模型

macOS 13+、Windows 10 1903+ 和 Windows 11 x64 的普通模式通过 sherpa-onnx 和 SenseVoice Small 在本机 CPU 上听写。默认 INT8 权重约 240 MB，支持普通话和中英混说。也可使用兼容 sherpa-onnx 的自备 SenseVoice Small 模型。

**在悬浮窗中设置。** 任务结束并关麦后，在桌面助手打开「更多操作 → 设置 → 语音识别」。传统面板从「更多操作 → 语音识别」进入，开发版和首次配置模型的页面可直接点「语音识别」。

1. 准备自备模型，或解压[默认的 SenseVoice Small 模型包](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2)，点「选择本地目录…」，选择直接包含 `model.int8.onnx` 或 `model.onnx` 以及配套 `tokens.txt` 的文件夹。如有两种权重，优先使用 `model.int8.onnx`。
2. 面板在独立进程中试加载模型并解码一秒静音，无需开启麦克风，也不要求与官方文件的摘要一致。缺少文件或试解码失败时，原配置保持不变。补齐文件后可点「重新校验」。
3. 点「保存并直接使用」从所选目录加载，文件需保留在原处。点「导入默认缓存」会把两个文件复制到 `~/.computer-use/voice/sensevoice-local/` 并切换到默认模型，之后可以移走原目录。使用本地目录时也可点「恢复默认模型」。

面板保存时会再次校验本地文件。普通模式会重新加载听写模型，当前会话和草稿保留，麦克风保持关闭。「校验通过」表示试解码成功，实际识别效果取决于模型与词表。「当前听写模型已加载」表示本地识别进程已完成准备。实时模式下的更改在切回普通模式后生效。

**手动配置本地目录。** 在 `~/.computer-use/agent/config.yaml` 顶层添加以下配置，修改后重启。使用 `--config` 时，编辑该参数指定的 YAML 或 JSON 文件。

```yaml
asr:
  model_dir: "~/语音模型/SenseVoice Small"
```

也可填写绝对路径（如 Windows 上的 `D:/语音模型/SenseVoice Small`）或相对于配置文件所在目录的路径（如 `./models/sensevoice`）。桌面助手、普通模式悬浮窗和普通模式的 `--voice` 控制台直接读取该目录，不修改、复制或下载听写模型。目录不可用或试解码失败时，客户端提示听写错误，不会改用默认缓存。文字输入和实时模式不受影响。控制台单独准备 Silero 人声检测模型。

**使用默认模型。** 未设置 `asr.model_dir` 时，优先使用手动导入的模型，再使用下载缓存中的模型。两者分别保存，自动下载不会覆盖导入的文件。缓存缺失或损坏时，macOS 和 Windows 桌面安装包直接读取内置模型，面板显示「当前 · 内置模型」。首次听写无需下载，也不会将内置文件复制到用户缓存。

- SDK wheel 和源码不含权重。仅在缓存和内置模型都不可用时，普通模式面板才会在后台下载并校验 sherpa-onnx 发布的模型包，必要时从 Hugging Face 镜像下载模型文件。下载期间仍可输入文字。下载失败后可重新开麦重试，或离线导入。仅启动实时模式不会下载听写模型。
- 如需离线导入，运行 `uv run --no-sync openjiuwen-cua --import-voice /path/to/sensevoice`，将上述目录中的文件校验后复制到默认缓存。

### 普通模式多人选声

在 macOS 或 Windows 上，执行一次 `uv run --extra live openjiuwen-cua --prepare-speakers`，然后重新启动普通模式面板。已有权重通过 SHA-256 校验后直接复用。缺少分离模型时面板提示选声不可用，仍可使用 SenseVoice 听写。开麦不会下载选声模型。

离线安装可以把以下两个文件放在同一目录，保留原文件名，执行 `uv run --extra live openjiuwen-cua --import-voice DIR`。也可以和 SenseVoice 一起导入。权重约 48 MB，保存到 `~/.computer-use/voice/`。版本和文件校验值见 [voice/model.py](../computer_use_agent/voice/model.py)。

- [convtasnet_16k.onnx](https://huggingface.co/welcomyou/convtasnet-libri2mix-16k-onnx/resolve/main/convtasnet_16k.onnx) 将重叠的语音分成两路。
- [3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx](https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx) 提供 CAM++ 说话人特征，辅助判断插话和短暂停顿后换人。缺少它时仍可按波形连续性和音量选声。

两端都将音频整理为 16 kHz、单声道、16 位 PCM，每 20 毫秒一帧。Mac 收到一块 100 毫秒的音频后拆成五帧，底层回调的延迟不变。Windows 保留原设备采样率和声道兼容，双声道先混为单声道，按句连续重采样。自动起句时，Mac 使用音量检测，Windows 结合 WebRTC VAD 和音量筛选。

单人讲话时直接识别原声。检测到两组持续的基频和谐波时才尝试分离。有人插话时尽量延续当前说话人，同时开口时优先选有效音量较大的那路。两路接近时，首次选择可多听一小段，从首次受影响的解码机会起共用 320 毫秒预算。到期用已有候选，关麦不再等新音频。若分离失败且没有可用候选，面板会提示重说。识别、分句稳定和消息传递还需要时间。

无需预录声纹，参考音频和说话人特征仅在本句处理期间使用。Agent 只收到选中一路的文字和原有分句事件。相近声线、极短的插话和三人同时说话仍可能串音。选声无法判断谁在对电脑下指令。实时模式沿用原有音频通路。

### 轻声听写与麦克风测试（macOS 和 Windows）

桌面助手前台、后台与传统面板普通模式使用相同的本机听写和轻声草稿。在「更多操作 → 设置 → 语音识别」中可以测试麦克风，传统面板从「更多操作 → 语音识别」进入。实时语音继续使用原有的检测与传输方式。

手动开麦后，如果连续约 400 毫秒检测到低于自动起句门槛的人声，面板会提示靠近麦克风、调高输入音量或减少背景声。每次开麦最多提醒一次。将鼠标悬停在提示上，可查看当时的输入音量、底噪、信噪比和起句门槛。

首句较轻时，面板会尝试在本机生成一份「轻声草稿」。点「填入」可关麦并把文字追加到已有输入，核对后再发送。草稿保留最近最多 1000 毫秒的开头音频，减少轻声首字丢失。系统在停顿、手动关麦或累计 15 秒时转写。正常音量的起句优先，后续补充和追问沿用原自动起句门槛。远处的人声也可能出现在草稿里，只有点击填入并发送才会把草稿交给 Agent。

两端都用 WebRTC VAD 每 20 毫秒判断一次人声。macOS 沿用原生 100 毫秒音量和起句门槛，Windows 使用 20 毫秒音量。轻声草稿要求在连续人声的 300 毫秒窗口内，至少有 200 毫秒达到草稿门槛。门槛从 −55 dBFS 起，结合底噪的 2.5 倍和近期人声音量调高。听写进程用最近 8 句成功转写的音量中位数估计正常音量，取其四分之一作为参考，最高为 −36 dBFS。切换输入设备或采集格式后重新估计。这些调整仅用于草稿。

在「语音识别 → 测试麦克风」中，先安静片刻，再用平常的音量说话。面板显示设备名称、实时电平和人声检测结果，5 秒后自动停麦。点「回放」可检查首字和尾音是否完整。测试单独运行，无需加载听写模型，不会提交任务。录音只保存在本机内存中，结束测试或关闭设置时清除。若回放中也缺字，可检查系统声音设置中的输入设备和音量。

### Windows 本机听写

Windows 实时模式在检测到人声后流式发送原始音频。首次在实时模式开麦时只准备 Silero 人声检测模型，无需下载听写模型。

面板首次构建需要准备 npm 依赖和 Electron，随后可运行 `uv run --no-sync python tests/manual/live/windows_dictation.py` 离线体验开发窗口。预览仅回显文字。普通模式使用 sounddevice 录音、WebRTC VAD 检测人声。识别在本机完成，音频只在内存中处理。

Windows 普通模式针对坐在电脑前说话的场景过滤较轻的背景声。连续 3 帧检测到人声，且前 2 帧音量都达到门槛时开始听写。安静时门槛为 −36 dBFS（每帧去除直流分量后的均方根值）。等待开口时，积累 200 毫秒非人声音频后，取最近最多 1 秒非人声帧的第 20 百分位音量，用其 2.5 倍调整门槛，最高约 −30.5 dBFS。触发时保留最近最多 240 毫秒的音频，句中和尾音沿用人声检测。音量受麦克风增益和环境影响，较响的远处人声仍可能触发听写。

在 Windows 麦克风隐私设置中允许桌面应用访问，选择默认输入设备。点击麦克风，正式版出现声波或开发版显示「本机听写」后即可说话。开发版显示临时文字，停顿约 1.2 秒定稿，也可按 Ctrl+Enter 提前结束本句。每句最长约 60 秒。执行中可补充，任务结束后 5 秒内开口可继续追问。停止任务保留麦克风，Esc 停止任务并关麦。附近人声也可能触发任务。若设备断开，选好默认麦克风后重新开麦。

#### 用 WAV 验证 Windows 面板

准备一段 16 位 PCM 单声道或双声道 WAV，每句之间留 2～4 秒静音。命令行在文件名后按顺序列出各句预期文字。回放程序用音频文件替代麦克风，通过隐藏的 Electron 窗口和本机听写预览检查临时文字、首句、后续补充和 5 秒自动关麦。加上 `--release` 可验证正式版保留手动输入的草稿，显示已提交的任务，并隐藏尚未提交的听写文字和回复正文。

```powershell
uv run --no-sync python tests/manual/live/windows_replay.py example.wav "打开浏览器" "搜索高铁票"
uv run --no-sync python tests/manual/live/windows_replay.py --release example.wav "打开浏览器" "搜索高铁票"
```

### macOS 语音

普通模式启动时在本机预加载 SenseVoice Small，切换到实时模式时释放。首次主动开麦时才请求麦克风权限，无需系统语音识别授权。启动、模型切换和文字任务都不会自动开麦。正式版开麦后保留输入框，麦克风按钮原位变成动态声波，点击声波即可关麦。开麦后持续监听，停顿约 1.2 秒定稿。检测到说话时可按 ⌘ Enter 提前发送本句，开发版也可点发送箭头。

普通模式每 100 毫秒计算一次音量。自动起句要求连续 200 毫秒达到当前音量门槛，且至少一块达到 −37 dBFS。连续两块低于 −37 dBFS 时，用两块中较低音量的 1.25 倍调高底噪门槛。停顿的前 200 毫秒保留原声，之后低于底噪门槛的音频按原时长静音，减少背景声被当作下一位说话人的情况。关麦时，已开口的短句可以提前定稿。首句较轻时可检查面板上的轻声草稿。较响的持续噪声仍可能触发听写。

| 模式 | 发送内容 | 执行期间的补充 |
| --- | --- | --- |
| 普通 | 本机听写的分句、更正和终稿，原始音频留在本机 | 同一句采用最新版本，保留其他语句和操作回执 |
| 实时 | 检测到人声后流式发送原始音频 | 沿用当前连接及任务上下文，语音和画面可能计费 |

### 普通模式分句、更正和开麦预热（Windows 和 macOS）

Windows 和 macOS 保留各自的录音方式，共用同一套本机识别和分句逻辑。传统面板普通模式、桌面助手前台和后台都接收已提交的分句、更正和终稿，原始音频留在本机。提前提交可能增加模型调用次数。

- SenseVoice Small 每次识别当前句已收集的音频。连续说话时，通常先收集 640 毫秒，再每隔约 320 毫秒刷新草稿。检测到约 200 或 400 毫秒的短停顿时，提前用最新音频识别。长句解码变慢时自动降低刷新频率，给收音和终稿留出时间。
- 中间稿可能自动补上标点。连续两次识别都包含同一段文字，才按标点、动作短语或停顿提前提交。“帮我打开，”仍缺少对象，会等后续语音。先听到“打开日历。”，随后听到“打开日历，然后新建日程。”，此时只提交“打开日历”，后半句等待确认。分句时尽量保留完整的小数、网址和引号内正文。
- 短停顿本身不算一次识别。明确的动作和对象可在停顿约 200 毫秒后提交，其他较完整的短语等待约 400 毫秒。停顿约 1.2 秒或手动结束本句时，直接识别完整音频并提交终稿。
- 开发版「调试 → 事件」展示中间稿、音频停顿、提交原因、版本和终稿。可在「耗时」中对照模型和工具调用，语音标记为相对时刻，负值表示首次任务提交之前。听写按面板收到事件的时间标记，模型和工具耗时使用后端时钟，跨进程对照存在传输误差。语音标记不计入耗时占比。首次提交前在每轮收音中最多缓存 128 条标记，每个任务在内存中保留最近 256 条。复制调试内容时请注意听写隐私。
- 已提交的文字发生改写时，暂停该任务尚未派发的工具调用。更正的分句连续两次一致就更新，后半句可以继续增长。空白或仅含标点的中间稿会打断连续确认，不会触发或解除暂停。恢复原文就解除暂停。终稿直接生效，同文终稿只唤醒还在等定稿的模型。
- 如果模型请求已失败，随后到达的同文终稿不会重启任务。面板保留失败提示，正常进入 5 秒续听倒计时。新的分句和有效更正仍可继续处理。
- macOS 本机听写按收到的音频计算一分钟上限。恰好在上限检测到正常句尾时，照常提交终稿。录音达到上限仍未断句时，面板会关麦。没有有效文字就安静结束，有文字则保留为草稿。点「填入」后，先核对已执行的步骤和可能缺失的尾句，再决定发送哪些内容。
- 模型按实际效果判断可逆性。明确且可逆的步骤可先做，发送、发布等难以撤回的操作应等终稿。只有能确认由自己完成、可以撤回且不影响用户后续编辑的操作，才自动修正。已派发的脚本可能继续执行，客户端无法逐行拦截。
- 关麦立即停止收音，已录入的尾音继续识别。终稿为空时，已提交且没有更正的分句仍然有效。如果识别在更正尚未确认时中断，面板会报告听写未完成，助手保留已有进度，暂停按旧句执行。同一句随后若给出有效终稿，用该终稿替换先前的识别失败。结束本句后约 4 秒仍无终稿、且没有已提交文字时，保留已有进度，必要时追问。重新开麦会立即收音并按顺序识别。macOS 最多保留 8 轮，每轮最多暂存 300 个音频块或断句标记，超出时提示。
- 上一句还没处理完时重新开麦，先暂停后续派发。新麦克风就绪后约 300 毫秒内没有检测到人声就恢复。检测到人声则等新分句或终稿，合并指令后再决策。人声本身不会取消任务。

普通模式使用北京百炼的 `qwen4-35b-a3b` Chat Completions 时，空闲开麦会异步预热固定桌面提示词和工具定义。即使开麦后没有说话，这次请求也可能计费。预热不带语音、会话历史或截图，不执行工具。首句提交时若预热还在进行，就等到完成或失败，最晚等到开麦后 2 秒。等待期间的更正合并进首次请求。后续句子不再等待，业务推理与工具执行仍各自串行。命中或创建缓存后 5 分钟内复用，失败时按原流程继续。开发版耗时图单列预热和正式请求的缓存用量，未收到用量时不推定命中。

### 结束收音与停止任务

macOS 实时首句 12 秒未检测到人声会关麦，不上传缓存。每句最长约 60 秒。已经开麦时，任务完成后继续听 5 秒，截止前开口的语句可以说完。关麦结束收音，已提交的任务继续处理，仍在录制的实时首句会取消。普通模式停止任务后保留麦克风状态，下一句作为新任务。Esc 请求停止任务并关麦。已派发的动作可能生效，请核对结果。

**旁人的说话也可能成为任务输入。** 客户端不判断说话者身份或语义，不会把语音单独发给分类模型。说“停止”也作为普通补充交给任务模型，不能代替 Esc。处理敏感操作时建议关麦并使用文字。

#### 悬浮窗与后端

`cli/desktop/bridge.ts` 按任务和收音标识转交事件。macOS 的 `VoiceCapture` 和 Windows 本机语音辅助进程在采音时钟上判断句末和追问截止。普通模式下，`mac-voice.ts` 将 16 kHz 单声道 PCM 转交本机独立的 `mac_voice.py` 进程。每句使用独立的识别流，原始音频不进入渲染进程和任务模型。Electron 与 Python 通过子进程标准输入输出通信。`cli/live.py` 只读取一次面板消息，按当前模式转交给普通模式的 `Session` 或实时模式的 `Stream`。切换时使用新的标识隔离旧回调。`RealtimeSession` 定义收发协议，`RealtimeRuntime` 负责媒体分段和逐项回执。

#### 实时模式首句与插话检测

- macOS 26 及以上版本优先使用 `SpeechAnalyzer`，搭配 `SpeechDetector(reportResults: true)` 和已安装的中文 `DictationTranscriber`。按 [Apple 的模块说明](https://developer.apple.com/documentation/speech/speechdetector)，检测器需要配合转写模块使用。[检测结果流](https://developer.apple.com/documentation/speech/speechdetector/results)可能只报告错误，因此也使用非空听写结果的音频时间范围判断人声活动。客户端不保存或上传转写文本。
- 系统或构建工具链不支持、缺少中文听写资源或检测器出错时，回退到本机音量检测。持续约 0.2 秒超过阈值即可触发，非人声噪声也可能误触发。不会自动下载语言资源。
- 原生检测有延迟。为保留起音，触发后会将最近最多 3 秒的原始音频（音量检测下约 0.3 秒）连同后续新语音发送给实时模型，可能包含短暂背景音。首句中，若声音前有至少 1.2 秒近乎无声的间隔，缓存只保留该声音前约 0.1 秒及之后的音频。音频仅暂存在内存中。
- 首句和补充语音都持续检测到句尾。原生检测确认约 1.2 秒没有人声时自动提交。系统未提供完整静音区间时，复用普通模式的动态音量阈值，结合最近一次人声的时间判断停顿。轻声续说会推迟提交。
- 网络短暂变慢时，首句按音频字节数在内存中缓冲，单句上限约 60 秒。结束本句后，已接收的音频按顺序传完再提交。点击停止或按 Esc 可以取消发送。上传超时会明确提示，客户端不会自动重发。

## 运行一次观察

在源码根目录按[构建指南](build-from-source.md)准备 Python 3.12 和平台依赖。以下命令使用已配置的实时模型。已安装悬浮窗的用户可沿用 `--extra live` 环境，直接执行后两条命令。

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

一次桌面操作经过以下步骤。

1. Harness 收到完整工具调用并逐个执行。派发前重验窗口身份和用户授权。Toolkit 在 MCP 连接锁内执行最后检查，失效的调用会收到未派发回执。
2. 工具执行期间继续按 `--fps` 采集，过滤连续相同画面。每次工具结束立即再读一次。短于采样间隔的瞬时变化仍有可能遗漏。
3. 普通 CUA 和实时任务共用 [回执判断](../computer_use_agent/outcome.py) 以及 [SDK 诊断](../computer_use_agent/diagnosis.py)。Harness 保留当前调用的结构化进度和操作回执，实时连接接收工具正文和执行进度。原任务、原始截图和完整 MCP 封装不随每次回执重复发送。
4. 模型结合新输入、实际回执和终态继续决策。已经派发的脚本不会因为后续画面变化而中途切换目标。

画面中的像素位置和窗口引用属于采样会话，工具仍须在自己的会话内重新定位。取消或连接中断时不会自动重放，已派发动作可能产生了效果，重试前应先检查目标状态。

## 调度与结果核验

文字、WAV、麦克风和窗口画面使用同一实时会话协议。只观察时不会注册桌面工具。启用操作后，实时客户端将已确认的工具调用交给 `ComputerUseAgent.stream` 和 openJiuwen Harness，复用本地 Toolkit、MCP 和原生驱动。工具结果按调用 ID 逐个匹配，根据适配器的协议要求回传结果和变化帧。模型服务维护本次请求的媒体历史，主连接只接收新增语音和变化画面。传输中断时不自动重放工具调用。

### 多步任务如何结束

实时悬浮窗和命令行的 `--mode execute` 使用同一套规则。语音和文字任务都适用。即使没有共享窗口，模型也能通过 SDK 读取应用内容并继续操作。“只观察”只回答问题，不派发桌面动作。

例如要求“打开日历并创建会议”时，查询到日历已安装只完成了第一步。模型应继续打开应用，缺少会议时间时向你提问。如果任务已结束，再次发送会开启新会话，请说明完整任务和已有进度。

- 完整语句结束后，模型只描述下一步、没有调用工具时，客户端在原会话请求它继续。多步任务合计最多自动纠偏两次。纯文字回复后的纠偏沿用原指令，不会重开麦克风或重发录音。新增响应可能产生费用。
- 模型用单独的 `finish_task` 报告结论。该调用由客户端处理，不操作电脑。声称完成时，模型必须引用最近一次工具结果中来自 SDK 的回读原文，或描述最近一次操作后采样的共享窗口画面。客户端校验文字来源或画面是否已提供。目标是否达成由模型判断，开发版可查看核对依据。共享窗口可能与实际操作窗口不同，请核对目标。
- 应用启动、数据写入和业务字段分别核对。标题里的文字不能证明对应字段已经设置。缺少日期、目标或授权时用 `needs_input` 提问。只有部分结果可核实时用 `partial`，同时提交核验依据和 `remaining` 待核实项。面板保留已核实与已派发的回执。桌面查询未派发时，也不能改用普通问答 `answered` 绕过核验。
- 执行结果不确定时，客户端阻止再次派发尚未回读的相同代码，要求先查看结果。不同写法可能产生同一效果，涉及提交、发送或预约时仍需核对。遇到停止、断连或任务上限时，不自动重跑。
- 正式版在「更多操作」里显示部分完成、受阻或结果未核实等信息。开发版会显示任务状态，“就绪”表示可以接收新任务。命令行遇到部分完成、缺信息、受阻或未核实时返回退出码 `3`。

### 实时上下文和诊断

实时模式采用精简的桌面工具说明。共享窗口时，模型优先看最新画面，再从 SDK 文字中确认目标、控件编号和状态。开发版会显示等待首帧、已发送的帧数及采集失败状态。未共享时模型只能依靠工具文字和主动提供的输入。句末如果模型仍沿用半句的等待决定，客户端会在同一连接内提示一次语音已经结束，请模型复核剩余步骤。重复等待将返回待补充状态。

**看清小字。** 启用桌面操作并共享窗口后，模型可以单独调用 `inspect_region`。它用上次决策所见完整窗口的原图裁出局部，按同样的图像上限发送。矩形为从左上角起算的千分比坐标 `[左, 上, 右, 下]`。两次桌面工具派发之间最多尝试两次。未共享、混合调用或画面已更新时不发送裁剪图。放大不改变桌面操作目标，也不产生新的操作后核验证据。发送局部图会增加图像和配套静音用量，时间线以 `detail` 标出。

**定位和核对。** 优先使用界面上的控件、链接和搜索结果。不要从追踪链接或编号拼装目标地址。可见文字有时只属于控件的值，按名称找不到时应核对元素编号和可操作的父控件。必要时可用 `app.read(window=w, view="both", visual="always")` 获取本机 OCR 标签和视觉引用。面板优先独立采集窗口。固定共享时只跟踪同一窗口，关闭画面时不会通过工具回执补发截图。

**自动跟随的范围。** macOS 面板记录最近确认的外部前台窗口。面板取得焦点时只复查原应用实例和同一原生窗口号，读取暂时失败时短暂重试。文字任务在连接前采集首帧。实时首句检测到人声后解析前台窗口并开始采集。没有可信目标时不扩大到全屏，不借用同名窗口，也不跟随用户随后切换的应用。

工具和面板的 SDK 会话各自分配编号。工具将 SDK 明确观察的窗口与本次窗口目录核对，通过本机进程和窗口号关联采样器。即使无障碍树缺失或标题改变，只要能确认唯一的物理窗口，仍可恢复图像。单独列窗、脚本打印或启动回执不能触发切换。使用旧驱动时，无法核对面板指定的原生身份会导致首帧缺失，请同步更新驱动。缺少原生编号的工具观察仍可通过唯一目录标题关联。

**采集失败时。** 开发版提示首次失败原因，实际上传恢复后再显示恢复状态。脱敏诊断中的 `initial_vision_error` 和 `vision_recoveries` 分别记录首帧前的首次失败分类和恢复次数。在自动跟随模式中，若独立采样器无法取图，可使用本次工具回执中的已核实窗口截图。只接受同一次观察、同一目标及其已确认附属窗口的画面，核对图片标识、位置和摘要。不会发送其他窗口合成图、脚本打印的图片或之前工具的旧图。开发版会标出「工具截图」。如果窗口从系统可见列表消失，请将它恢复到当前桌面。没有可信画面时，模型仍可继续读取 SDK 文字。

**工具正文与核验。** 实时模式沿用普通 CUA 交付的 SDK 观察文本。窗口画面、任务关键词和最近一轮 Token 用量都不会触发额外的 AX 树裁剪。长列表和长链接可能增加单轮输入量。文字核验只接受实际交付的 SDK 回读，脚本打印不能证明操作完成。

**脚本与失败恢复。** 实时桌面工具使用 CUA 的[公共脚本预检](../computer_use_agent/script_policy.py)，在派发前检查 Python 语法树。支持公开 SDK 和常用的内存数据处理，拦截直接启动外部程序、访问文件或网络、动态执行等调用。被拒绝的脚本不计入派发额度。这项检查不能提供 Python 沙箱隔离。普通 MCP 使用方式保持不变。

导入、应用未匹配、变量未绑定、应用启动、窗口查找、引用过期等错误会附带相应 SDK 用法。当相同脚本连续两次以相同错误和目标明确失败，且没有派发回执或可能生效的操作时，原样重试会收到未派发提示。模型可以重新观察、更换操作或报告受阻。已派发、部分生效或效果不确定时，仍需先核对实际结果。

使用 `--metrics` 时，`tool_sent_chars` 统计发送的工具正文字符数。`tool_sent_bytes` 统计执行器生成的 JSON 回执字节数，不含运行时追加的意图变更和 WebSocket 封装。`tool_image_frames` 统计回执后提供的终态帧。服务端每轮上报的输入 Token 记在时间线的 `response_done`，`last_input_tokens` 和 `peak_input_tokens` 分别是最后一轮和已知单轮最高值。

`input_tokens` 为各轮输入之和，不能当作当前上下文占用。实时模型由服务端维护历史，关闭本地自动上下文压缩。压缩本地历史无法释放服务端上下文，额外请求还可能取走下一条实时决策。普通模型和宿主自行管理历史的会话保持原策略。

**任务诊断。** 开发版显示最近成功的读取或操作、失败调用序号、已知原因和执行回执。无写入回执时仍应以实际桌面为准。面板任务正常结束或取消时，会在下面的诊断目录保留最近 128 份 `session-*.jsonl` 摘要。按时间、`outcome` 和 `failure_kind` 区分受阻、未核实、已停止和服务异常。`vision_mode`、`vision_state`、`frames_sent`、`detail_frames` 分别记录采样方式、最后状态、发送帧数和放大帧数。自动跟随中如有采集失败，`last_vision_error` 保留最近一次失败类别，后续恢复以状态和帧数为准。`requests_with_frame` 统计有可用画面的推理请求数。服务端有上报时，`last_video_tokens` 和 `peak_video_tokens` 分别记录末轮和单轮最高视频输入 Token，可能包含之前的画面。本地 `--metrics` 时间线还会在 `response_done` 记录当轮 `video_tokens`。帧数只代表客户端已发送，视频 Token 只代表服务端计量，判断模型是否正确读图仍需独立核验。摘要不保存窗口名称、画面、语音或模型回答。

`frames_by_source` 区分实时采样（`live`）、本次工具截图（`fallback`）、裁剪（`detail`）及静态图（`static`）。`capture_failures` 按阶段、异常类别和原因汇总。最近 64 次请求存于 `vision_requests`，包含发起推理时的可用画面、是否有新图、图片来源、是否收到完整响应及该轮视频用量。无计量时 `video_tokens` 为 `null`。未变化的画面可复用。仅上传后又清空的帧不计为该轮新图。

运行时异常会在开发版和命令行提示诊断号。按诊断号查找 `~/.computer-use/logs/realtime/failure-*-<诊断号>.jsonl`，设置 `COMPUTER_USE_LOG_DIR` 时在该目录的 `realtime/` 下查找。每次失败保留一条记录，最近 128 份可查。记录包含阶段、已知错误码和统计数字，无异常原文、密钥、工具脚本、用户输入或音视频。该约束仅针对新增诊断文件，SDK 操作轨迹按原设置记录。主动停止不记为异常。遇到中断时先确认已派发操作的实际效果。

## Python 接口

桌面任务沿用 [CLI 的 run_turn](../computer_use_agent/cli/realtime.py)。以下只观察示例直接使用统一运行时。把实时模型配置为默认模型即可运行。

```python
import asyncio
import sys

from computer_use_agent.cli.realtime_config import load_profile
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import RealtimeRuntime


async def main():
    async with load_profile().session(text="请介绍一下你的能力") as session:
        runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, sys.stdout.write, execute=False)
        async with runtime.running(None, None):
            await runtime.next_decision()
            await runtime.settle({})


asyncio.run(main())
```

原来的 `run_response` 和适配器 `commit()` 接口已移除。运行时管理单一接收协程、发送队列、输入分段、工具回执、重采样和新一轮决策。只做底层协议验证时，可用 `push_audio()` 和 `stream_frame()` 发送新增媒体，调用 `decide()` 后从 `response()` 消费文字和完整响应。每个工具结果由 `send_tool_result()` 按调用 ID 发送。仅接收完整、未重复的调用。

### 新增适配器

实现 [RealtimeSession](../computer_use_agent/realtime/session.py) 和异步上下文管理。通过 `supports_incremental` 声明是否支持句中决策和工具回执前的复核。协议适配器负责音频格式、媒体顺序、工具回传和取消。兼容的事件协议可以复用 [WebSocketSession](../computer_use_agent/realtime/websocket_session.py) 的握手、响应和调用 ID 校验。在 [ADAPTERS](../computer_use_agent/cli/realtime_config.py) 注册构造函数、默认模型和凭据说明。构造时只校验本地参数，进入异步上下文时才建立连接。

## 验证与指标

`--metrics` 在标准错误流输出一行 JSON，包含会话总耗时、发送帧数、工具开始次数、从开始提交到首次调用 Toolkit 的耗时、调用间隔、调用时最近一次所发窗口画面的帧龄，以及各响应累计的输入和输出 Token。时间单位为毫秒。缺少计量或帧时间戳时记为 `null`。`completed` 仅代表会话正常收尾，任务成功率应按实际任务验收结果另计。执行模式另报 `outcome` 和 `corrections`。控制调用不占桌面操作名额。

```sh
uv run --extra realtime pytest tests/unit_tests/realtime
uv run --no-sync python tests/manual/qwen_realtime.py --text
uv run --no-sync python tests/manual/qwen_realtime.py --help
```

第一条命令运行离线测试，覆盖百炼和 OpenAI 的模拟 WebSocket 服务。`tests/manual/qwen_realtime.py` 是百炼专项脚本，不读取实时配置文件。它的两种真实验证都消耗百炼额度，均使用合成画面，不访问桌面。`--text` 无需音频文件，要求模型调用一次本地工具，识别操作前、操作中和结束时的圆形颜色。工具回执不包含答案。音频验证按 `--help` 中的语句准备 WAV 并传入路径，检查两帧颜色顺序和本地工具回执。

在前端目录 `computer_use_agent/cli/desktop` 运行 `npm ci --ignore-scripts`、`npm test` 验证消息与界面。在仓库根目录的图形会话中，使用含测试和 Agent 依赖的环境运行 `uv run --no-sync python -m pytest tests/manual/electron_panel.py`，可打开两个实际窗口，检查本地回环模型、工具、停止和会话重建。该测试模拟驱动权限，不验证系统授权。macOS 上还可运行合成音频和窗口身份测试。测试不录音，不连接百炼，也不打开系统设置。

```sh
work=$(mktemp -d)
panel=computer_use_agent/cli/panel
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" tests/native/live/MicrophoneTests.swift -o "$work/mic"
"$work/mic"
xcrun swiftc -swift-version 5 "$panel/Microphone.swift" "$panel/ForegroundTracker.swift" "$panel/VoiceCapture.swift" "$panel/LocalDictation.swift" "$panel/VoiceActivity.swift" tests/native/realtime/PanelTests.swift -o "$work/panel"
"$work/panel"
```

协议依据包括[百炼实时模型接入指南](https://help.aliyun.com/zh/model-studio/realtime)、[客户端事件](https://help.aliyun.com/zh/model-studio/client-events)和[服务端事件](https://help.aliyun.com/zh/model-studio/server-events)。

OpenAI 适配器参考 [Realtime WebSocket](https://developers.openai.com/api/docs/guides/realtime-websocket/) 和 [Realtime conversations](https://developers.openai.com/api/docs/guides/realtime-conversations/)。

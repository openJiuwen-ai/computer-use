<div align="center">

**Computer Use · openJiuwen**

<h1>Your agent has a plan.<br> Give it a desktop.</h1>

openJiuwen 的跨平台桌面好帮手。<br>
看清界面，动手操作，再确认结果。

[**开始使用 →**](#开始使用) &nbsp; · &nbsp; [MCP](docs/mcp.md) &nbsp; · &nbsp; [DeepAgent](docs/deepagent.md) &nbsp; · &nbsp; [Benchmark](#benchmark) &nbsp; · &nbsp; [English](README.md)

| Baba Is You · 解谜操作 | Blender · 场景编辑 |
| :---: | :---: |
| ![Baba Is You 操作关键帧：移动、推动石头、绕过障碍，最后出现通关画面。](docs/assets/baba-is-you-preview.gif) | [![Blender 操作精选：调整底座、设置球体材质、旋转轨道圆环。](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| [走到旗帜](docs/assets/baba-is-you-preview.gif) | [查看或下载完整演示 ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>两者均为演示剪辑，播放时长不代表实际任务耗时。</sub>

**macOS · Windows · Linux**

</div>

## Introduction

模型决定下一步，**操控引擎把它落实为桌面操作。**

**读取。** 获取应用的无障碍树和截图，通过控件名称、观察中的编号或图上的坐标定位。

**操作。** 沿着 `Computer → App → Element` 点击、输入、滚动与拖动。macOS 和 Windows 的 App / Element 操作默认优先使用后台或定向路线。实验功能 [`Computer(input_mode="foreground")`](docs/mcp.md#实验性前台输入) 可在读取前置前目标窗口，并使用系统鼠标和键盘操作。

**确认。** 结合动作回执和写后观察核对结果。若证据不足，再按需读取界面。

## 开始使用

### 交给 Agent

将对应文案发送给能修改项目代码、执行命令的编程 Agent：

**通过 MCP 接入：**

```text
请阅读 https://gitcode.com/openJiuwen/computer-use/blob/main/docs/mcp.md，按文档从源码构建安装 Computer Use，通过 MCP 接入我正在使用的 Agent 并验证接入。
```

**接入 DeepAgent：**

```text
请阅读 https://gitcode.com/openJiuwen/computer-use/blob/main/docs/deepagent.md，按文档从源码构建安装 Computer Use，将 Computer Use DeepAgent 接入当前项目并验证接入。
```

### 自己接入

| 你已有… | 接入方式 | 从这里开始 |
| :--- | :--- | :--- |
| 支持 MCP 的 Agent | **MCP** | [为它接上桌面工具](docs/mcp.md#3-接入自己的-agent) |
| Python 代码 | **SDK** | 下方完整示例 · [完整接口](computer_use_engine/__init__.pyi) |
| openJiuwen 应用 | **DeepAgent** | [集成到你的应用](docs/deepagent.md) |
| 三端文字输入，Windows 和 macOS 语音输入 | **openJiuwen CUA** | [启动桌面悬浮窗](#openjiuwen-cua-悬浮窗) |
| 文字任务与实时音视频输入 | **Qwen Omni Realtime / OpenAI Realtime** | [观察窗口与调用桌面工具](docs/realtime.md) |

**从 MCP 开始。** 在要操作的电脑上运行，保持图形桌面已登录、未锁屏。先按[构建指南](docs/build-from-source.md)准备平台工具链和依赖，然后：

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

<details>
<summary><strong>连接 MCP 客户端</strong></summary>

在支持 `mcpServers` 的客户端中添加：

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

将 `command` 替换为本机仓库中可执行文件的绝对路径。Windows 使用 `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`。启用连接器并重新连接 MCP，应能发现 `computer_use` 和 `computer_use_reset`；使用截图还需客户端和模型都支持图片输入。[完整配置说明 →](docs/mcp.md#3-接入自己的-agent)

</details>

接着，让 Agent 看一眼你的桌面：

> 请使用 computer_use 列出正在运行的应用，并读取我指定的应用窗口。

接入 DeepAgent 时，将 `--extra mcp` 换成 `--extra agent`，再[配置模型](docs/deepagent.md)。也可以通过它的 CLI 直接交代任务。

<details>
<summary><strong>平台支持与运行要求</strong></summary>

| 平台 | 运行条件 |
| --- | --- |
| macOS | macOS 14.0+，Apple 芯片或 Intel；读取与控制应用需要辅助功能权限，截图需要屏幕录制权限。 |
| Windows | Windows 10 1903 / Build 18362+ 或 Windows 11，x64；需要 .NET Framework 4.8 或 4.8.1。 |
| Linux | glibc，x86_64 或 ARM64；需要 PyGObject、AT-SPI 2、图形会话的 D-Bus，以及 X11 / xkbcommon。截图与模拟键鼠需要 X11；Wayland 可读取应用的无障碍树并执行应用暴露的无障碍动作。 |

ComputerUseEngine / MCP 使用标准版 CPython 3.11–3.15，DeepAgent 使用 3.11–3.13。Linux 驱动还需要能加载 PyGObject 的系统 Python 3.11+。Debian 13 的 AT-SPI 已验证；Debian 12 自带版本可能在应用枚举时超时。预编译 wheel 须匹配操作系统、架构与 glibc 要求。详见[平台构建指南](docs/build-from-source.md)。

</details>

<details>
<summary><strong>运行完整 Python 示例</strong></summary>

完成上方安装后，保存为 `try_desktop.py`，运行 `uv run --python 3.12 --no-sync python try_desktop.py`。从打印的观察中选择应用和控件。

```python
from computer_use import Computer

with Computer() as computer:
    for item in computer.list_apps():
        print(item.id, item.display_name)

    app = computer.app(int(input("App ID: ")))
    print(app.read().text)

    target = int(input("Element ref: "))
    result = app.element(target).click()
    print(result.status)
    print(app.read().text)
```

需要截图时使用 `app.read(view="both")`；MCP 会把文字、图片和动作回执交给 Agent。游戏与自绘画布可结合[截图坐标与全局输入](docs/mcp.md#4-接口使用参考)。

</details>

macOS 父进程驱动支持一个由宿主管理的只读浮窗。启动驱动前，将 `COMPUTER_USE_MACOS_PASSIVE_WINDOW` 设为 `进程号:窗口号`（十进制 PID 和 AppKit 的 `windowNumber`）。仅该窗口从桌面截图、窗口目录和遮挡判断中排除。宿主须保证它在执行时不接收键鼠输入，窗口身份变更后重新启动驱动。此设置不改变实际输入的接收者。

「冰羽」用同一套颜色标记点击、拖动和滚动。桌面指针主体宽约 17 个逻辑点。绘制区域在四边保留余量，靠近屏幕边缘时箭头可向内翻转，点击位置保持不变。

桌面助手从首次全局观察到本轮结束持续显示指针，包括等待模型和用键盘输入期间。macOS 的多个输入连接共用一个箭头。手动移动鼠标或触控板时恢复系统指针，停手一秒后在当前位置恢复冰羽。无法安全隐藏系统指针时保留系统指针。Windows 在可见的系统指针周围显示冰蓝色环，系统隐藏指针时才绘制冰羽箭头。普通 SDK 会话仍按操作显示反馈。设置 `COMPUTER_USE_POINTER=0` 可关闭指针反馈。

### openJiuwen CUA 悬浮窗

macOS 和 Windows 的[安装包](PACKAGING.md#桌面助手安装包)默认打开[桌面助手](computer_use_agent/async_agent/README.md)。普通模型和实时模型启动时都默认在前台操作，使用全局键鼠。空闲且关麦时，点击底栏「前台」并选择「后台操作」，可关闭全局键鼠，改为定向操作应用。两种模式分别保留会话，都可能向模型发送指令、截图、无障碍信息和历史。拖动浮窗边缘的空白处可移动窗口。通过「更多操作 → 设置 → 界面语言」切换中文或英文。

安装包内置 SenseVoice Small，首次听写可离线加载。也可在「更多操作 → 设置 → 语音识别」中[校验本地模型、直接使用或导入默认缓存](docs/realtime.md#本机听写模型)。

源码使用 `--extra desktop --extra agent` 安装两种模式的依赖，构建 SDK 后运行 `uv run --no-sync openjiuwen-cua --async-agent`。

**配置首个模型。** 首次启动时如果还没有模型，悬浮窗会打开配置页。选择服务商，确认服务地址（Base URL）和模型名，按需填写 API Key。可选的别名用于菜单显示，实际请求使用模型名。面板在本地识别[协议与模型能力](computer_use_agent/async_agent/PROVIDERS.md)。前台和后台均支持 Chat Completions 和 Responses。选择 Realtime 协议可配置 [OpenAI 或百炼实时模型](docs/realtime.md#在悬浮窗中配置模型)。

可先点「测试连接」。桌面助手发送合成色块和文字，检查视觉和流式回复，并按可用能力测试快慢档请求与文件引用。实时模式建立 WebSocket 连接并等待服务确认会话。测试不采集桌面或麦克风，可能产生服务费用。普通模型点击「保存并使用」开启会话。新增实时模型时，点「保存配置」保留当前会话，再从模型列表中选用。实时模型支持前台和后台操作，沿用当前执行方式。空闲且关麦后可直接切换前后台。

**切换和管理模型。** 空闲且关麦后，点击模型名。可直接切换或选择「添加模型」。切换成功后新建会话并恢复对应草稿，失败时保留原会话。在「管理模型」中可编辑模型、删除非当前模型，或为普通模型和实时模型选择「设为默认」。默认模型在下次启动时生效，当前会话和前后台设置保持不变。

**共享模型。** 两种模式共用 `~/.computer-use/agent/config.yaml` 顶层的 `models`，缺省时读取已有的 `config.json`。新填的 API Key 存入系统凭据库。两种模式使用同一个 Chat Completions 条目及其密钥引用，编辑或删除该条目会影响两种模式。桌面操作权限各自生效。

**本地日志**可能含屏幕内容。摘要、详情和截图分别保留 30、7 和 3 天。在「更多操作 → 运行日志」导出摘要或确认导出完整内容。详见[留存与导出](computer_use_agent/async_agent/DIAGNOSTICS.md)。

#### 传统 Agent 与原生实时模式

macOS 13+、Windows 和 Linux 共用 Electron + TypeScript 前端和 Python Agent。三端支持文字任务，Windows 和 macOS 普通模式支持在本机听写普通话和中英混说。准备 Python 3.11～3.13、Node.js 22.12+ 和 npm，macOS 还需要 Xcode 命令行工具。

```zsh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync computer-use-build
uv run --no-sync openjiuwen-cua --legacy
```

选择 Realtime 时，可填写 OpenAI 或百炼的 WebSocket 地址。百炼可按地域和工作空间 ID 自动生成地址。详见[实时模型配置](docs/realtime.md#在悬浮窗中配置模型)。如需从命令行初始化配置文件，可运行 `uv run --no-sync computer-use-agent --init-config`。

默认正式版执行时保留输入框，发送按钮原位变为停止按钮，下一条草稿在任务结束后可手动发送。开麦或执行时隐藏输入提示。执行中显示已提交的任务和当前步骤，不回显尚未提交的听写文字。必要的追问，以及未完成、受阻或结果未核实的状态，会显示在输入框附近。权限信息可在「更多操作」中查看。`uv run --no-sync openjiuwen-cua --legacy --dev` 打开开发版，可查看听写文字，展开「调试」查看每轮已有的公开输出、工具参数与回执、事件和用量。缺失数据留空，不额外调用模型。

在 Windows 和 macOS 上，正式版标题栏提供「新会话」和「更多操作」，开发版提供「新会话」和「收为状态条」。菜单在对应按钮旁独立展开，按 Esc 可关闭菜单，当前任务继续执行。

双击标题可收起悬浮窗。Windows 和 macOS 的正式版和开发版收起时均保持原宽并隐藏关闭按钮，点击右侧箭头展开后即可关闭。关闭按钮在 Windows 上位于右上角，在 macOS 和 Linux 上位于左上角。关闭窗口会停止当前任务并退出。macOS 也可双击 `openJiuwen CUA Live.command`。单次文字任务可用 `openjiuwen-cua --text '打开腾讯会议'`，直接在真实桌面执行。

首次打开时按锁文件下载依赖并编译，后续复用 `~/.computer-use/desktop/` 下的版本缓存。Electron 下载受限时可先设置环境变量 `ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/`。macOS 另行构建并签名本机语音和前台窗口组件。

在 macOS 和 Windows 上，正式版和开发版的悬浮窗、状态条及独立菜单会跟随系统外观切换浅色和深色，无需重启。Linux 保持浅色。三端默认使用半透明背景，启用减少透明度或高对比度时使用实色。macOS 主窗保留系统投影，独立下拉菜单使用毛玻璃。

在开发版打开「调试 → 耗时」，蓝条表示模型请求，绿条表示工具调用。图例实时显示两类调用各自的累计耗时及其占两类调用总耗时的比例，重叠区间分别计入。点击「最长」或已完成的步骤可跳转到「轨迹」查看该轮详情，悬停或复制可查看起止时间和调用 ID。普通模式按 Agent 的调用前后回调计时，实时模式记录模型请求到完整回复、桌面工具派发到本地返回的区间。横轴从后端开始记录算起，底部总耗时从面板启动任务算起。空白表示没有对应计时，缺少结束记录的步骤不参与最长耗时比较。

正式版从「更多操作」查看「本机权限」，开发版直接点击权限状态。macOS 可打开授权引导并重新检查，普通模式听写只需麦克风权限。Windows 请允许桌面应用访问麦克风。文字输入无需语音授权。

**macOS 和 Windows 听写模型。** 默认的 SenseVoice Small（约 240 MB）支持普通话和中英混说。也可使用通过试解码的自备 SenseVoice Small 模型。普通模式默认先检查用户缓存，再加载安装包内置模型。两者都不可用时，面板在后台下载并校验模型，期间可使用文字输入。在「更多操作 → 语音识别」中可[校验并使用本地目录或导入默认缓存](docs/realtime.md#本机听写模型)。也可配置 `asr.model_dir` 或运行 `openjiuwen-cua --import-voice DIR`。识别在本机 CPU 上运行，免密钥。开麦预热和任务模型请求可能计费。

**多人选声（可选）。** 运行 `uv run --extra live openjiuwen-cua --prepare-speakers` 下载约 48 MB 的[选声模型](docs/realtime.md#普通模式多人选声)，重启普通模式面板后生效。无需预录声纹。轮流讲话时，每句可换人。两人同时说话时，面板尽量保留一句中正在说话的人，同时开口时优先选择较响的一人。只提交选中一路的文字，仍可能听错或选错。

**本机听写。** 手动开麦后持续收音。Windows 和 macOS 普通模式共用分句、更正和开麦预热逻辑。连续两次识别一致的分句可在说话中或短暂停顿时提前提交，约 1.2 秒停顿后定稿。Windows 按 Ctrl+Enter、macOS 按 ⌘ Enter 可提前结束本句。关麦后继续识别已录入的尾音。两端实时模式均在检测到人声后流式发送原始语音。Windows 首次在实时模式开麦时单独准备 Silero 人声检测模型。

- 任务执行中说出的完整语句会追加到当前任务。任务结束后再听 5 秒，期限内开始的语句可以说完。旁人的声音也可能成为任务输入。纯文字任务不会自动开麦。
- 关麦会停止收音，当前任务继续。普通模式下可点击“停止任务”并保持麦克风状态，下一句作为新任务。菜单关闭时，按 Esc 可停止任务并关麦。已派发的操作可能生效，请先核对结果。
- 实时模式首句还在录制时关麦会取消该句。开发版可在任务结束后复制回复或清除显示。

**运行选项**

- 悬浮窗和 `--text` 均可运行脚本、跨应用操作，遵循 Agent 配置和系统权限。仅连接可信的模型服务。需要禁用全局输入时在配置中设置 `allow_global_input: false`。SDK 仍可通过 `app.read(window=ref)` 等方法指定单次操作的窗口。
- Linux 沿用 SDK 能力。X11 可通过 `xprop` 读取前台窗口，Wayland 仅提供已有的无障碍能力。Windows 语音与 macOS 使用同一条 `openjiuwen-cua` 命令，开麦后在本机听写或发送原始语音。
- 两个入口都可通过 `--config` 指定 `.yaml`、`.yml` 或 `.json` 文件。百炼 Qwen4 可将 `model` 设为 `qwen4-35b-a3b`，按所在地域填写 OpenAI 兼容的 `api_base`，用环境变量 `API_KEY` 提供密钥。请勿将密钥写入仓库。原有 `QWEN_BASE_URL` 与 `QWEN_API_KEY` 只适用于显式配置的本机回环服务。
- 手动配置多个模型时，将各自的连接配置放到 `models` 中，用 `default_model` 指定启动项。各条目可用 `api_key_env` 指定密钥变量名，`label` 设置菜单别名，`protocol` 选择 `chat_completions`、`responses` 或 `realtime`。可用 `--model-id voice` 临时选择[配置示例](docs/examples/models.yaml)中的模型。原有的 `realtime.json` 仍可使用。

普通模式的原始音频留在本机。指令、对话历史和任务所需的工具结果（可能包含截图和窗口内容）会发送至模型服务。悬浮窗和单次任务默认启用 `continuous_observation`，也可在 Agent 配置中显式开启或关闭。本机预览仅提供变化提示，不作为点击成功凭据。预览不可用时沿用 SDK 按需读取。模型流用于展示进度，工具仍在完整调用确认后执行。

#### 可选的实时音视频模式

下面的示例可在 Qwen4、百炼 Qwen Omni 和 OpenAI Realtime 之间切换。百炼使用 `DASHSCOPE_API_KEY`，实时模型还需同一业务空间的 `DASHSCOPE_WORKSPACE_ID`。OpenAI 实时模型使用 `OPENAI_REALTIME_API_KEY`。仅需配置所选模型的凭据。

```sh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync openjiuwen-cua --config docs/examples/models.yaml
```

实时悬浮窗固定启用桌面操作与自动跟随。发送任务时尝试采集前台窗口，之后跟随工具实际定位的目标。采集不可用时可使用同一工具回执中已核实的目标窗口截图。全局键鼠遵循宿主授权，界面无开关。统一清单可在顶层设置 `allow_global_input: true` 明确授权，实时模式默认不授权。配置中的 `max_calls` 可限制实时工具调用次数。

百炼 Qwen 支持实验性的[增量执行配置](docs/examples/realtime-incremental.yaml)。在操作桌面模式下，用户说完前就能派发明确且已获授权的步骤，包括提交操作。

后续语音通过原任务的实时连接发送，可能产生模型费用。从实时入口切回普通模式时，使用内置 MCP，禁用全局键鼠输入。[实时模式配置和验证](docs/realtime.md)

## 交互示例

[选一篇笔记，查看无障碍树](#如何读取电脑界面) · [比较一段 Python 的三次运行](#程序化调用)

想亲手改笔记、看无障碍树随输入更新，或改几行 Python 再运行，可以下载演示文件，用浏览器打开。无需安装 SDK。[交互演示（单个 HTML 文件）](docs/demos/computer-use.html) · [离线 ZIP](docs/demos/computer-use.zip)

### 如何读取电脑界面

`app.read(view="both")` 同时返回窗口截图和无障碍树。树给出控件的角色、名称和值，引擎利用控件边界、包含关系和行列对齐来压缩树。遇到画面里的文字，还可以通过 OCR 取得它在截图中的位置。

**选一篇备忘录**，展开看 Agent 在这个窗口里读到的标题和正文。

<details>
<summary>早班交接</summary>

```text
31 text field 笔记标题, Value: 早班交接
32 text area 笔记正文, Value: "今天的拣货单已放在打印机旁。\n交班前再核对一次箱数。"
```

交接事项分两行，树中的 `\n` 保留了正文的换行。

</details>

<details>
<summary>补给清单</summary>

```text
31 text field 笔记标题, Value: 补给清单
32 text area 笔记正文, Value: 咖啡豆、便签和备用电池。
```

在这篇笔记末尾加上「黑笔」后，再读同一个编辑区，编号仍是 `32`。

```text
32 text area 笔记正文, Value: 咖啡豆、便签、备用电池和黑笔。
```

<p><picture>
  <source media="(max-width: 650px)" srcset="docs/assets/readme/notes-zh-mobile.webp">
  <img src="docs/assets/readme/notes-zh.webp" alt="备忘录的文件夹、笔记列表和正文，以及同一窗口的无障碍树。正文编辑区和树中编号 32 的条目同时高亮。">
</picture></p>

</details>

### 如何操作

**你要点哪个目标？** 展开一个目标，看 SDK 怎样定位这次点击。

<details>
<summary>工具栏里的「导出」按钮</summary>

按钮在无障碍树中有名字，可以直接按名称操作。

```python
app.element("导出").click()
```

</details>

<details>
<summary>四键键盘电路板右下角的安装孔 H2</summary>

如果编辑器只把画布暴露为一个控件，就在窗口截图里定位安装孔。这张示意画布为 840 × 410 像素，H2 的中心在 `(694, 300)`。

<img src="docs/assets/readme/macropad-h2.webp" width="630" alt="四键键盘的电路板示意图。水平、垂直两条准线在右下角安装孔 H2 相交。">

```python
app.read(window=window_ref, view="both")
point = app.point((694, 300), window=window_ref)
app.click(at=point)
```

这里的 `app` 与 `window_ref` 来自已选定的应用和窗口。坐标从**这张截图**的左上角量起，SDK 将选点映射回原窗口。点击回执记录输入派发情况，再次读取窗口可以核对选中状态。[窗口定位与输入接口](docs/mcp.md#python-sdk)

</details>

<p><picture>
  <source media="(max-width: 540px)" srcset="docs/assets/readme/desktop-actions-mobile.webp">
  <img src="docs/assets/readme/desktop-actions.webp" alt="折纸指针、玻璃窗口和坐标底板的分解图。SDK 先读取窗口，再从截图建立定位点，最后点击。">
</picture></p>

### 程序化调用

一次 `computer_use` MCP 调用可以执行整段 Python。下面的程序同步导出设置，读到值相同就执行 `continue`，最后读回整个窗口。这里的 `app` 已绑定「导出设置」，字段编号来自该窗口的观察。

```python
target = {531: "release", 532: "png", 533: 1440}

for ref, value in target.items():
    field = app.element(ref)
    text = str(value)
    if field.read_text().text == text:
        continue
    field.type_text(text, replace=True)

print(app.read(view="tree").text)
```

起始设置为 `draft / png / 1080`。**每轮会写几个字段？** 选一轮看运行记录。

<details>
<summary>第一次同步</summary>

**4 次读取，2 次写入。** 文件名前缀 `531` 从 `draft` 变为 `release`，长边 `533` 从 `1080` 变为 `1440`。格式 `532` 已是 `png`，循环直接跳过。第 4 次读取是最后的整窗读回。

</details>

<details>
<summary>保持目标不变，再运行一次</summary>

**4 次读取，0 次写入。** 三个字段都执行了 `continue`，循环结束后仍会打印窗口。

```text
0 window 导出设置
	531 text field 文件名前缀, Value: release
	532 text field 格式, Value: png
	533 text field 长边 (px), Value: 1440
```

</details>

<details>
<summary>接着把目标长边改成 1080 × 2</summary>

**4 次读取，1 次写入。** 把代码中的 `533: 1440` 改为 `533: 1080 * 2`。Python 先算出 `2160`，只有长边需要更新。下面是最后一次读回的节选。

```text
533 text field 长边 (px), Value: 2160
```

</details>

[看前两轮的单步动图](docs/assets/readme/program-zh.gif) · [下载可编辑 Python 的演示（HTML）](docs/demos/computer-use.html)

在一次工具脚本中，已确定的操作可以直接顺序调用。每次输入立即执行并返回各自的回执。SDK 自动合并相容的写后观察。

```python
app.element(531).type_text("release", replace=True)
last = app.element(532).type_text("png", replace=True)
print(last.status)
```

如果下一步取决于界面变化，先看 `last.observation`，也可以直接用 `app.read()` 获取所需视图。相容的显式读取会同时满足写后观察。后续失败不会撤销已完成的输入，重试前先核对原目标。参见[一次调用中的多步操作与延迟结果](docs/mcp.md#多步操作与延迟结果)。

可以用 `control.state_in(observation)` 查看上次观察到的勾选状态，无需重新查询。
如果应用会给出本单特有的凭证，`status.read(until_text=expected, timeout_ms=1800)` 可以在原控件内等待，
只返回最后一次观察。若应用会更换提示文字控件，优先绑定包含它的稳定状态区。
仍需核对内容，等待结束时可能还是旧值。

### 每天早班的拣货单

仓库每天都要在桌面进销存里筛出待发货订单、按货位排序、核对库存并出单。第二天换了订单，同样的步骤可以复用，缺货的那一行则需要单独判断。

<details>
<summary>第二天换了一批订单，筛单规则相同</summary>

**Compile** 可以把验证过的筛单、排序步骤保存为带参数的方法。下一班传入新的日期，整批订单复用同一流程，减少逐步规划和模型调用。源码 SDK 中的 `computer.document("compile")` 提供方法编写与验证指南。[流程编译设计](https://gitcode.com/openJiuwen/computer-use/issues/4)

</details>

<details>
<summary>三行订单里，有一行库存不足</summary>

放映示例把缺货行标为待复核，其余两行继续出单。**Decisions** 提案描述了如何把这一处判断交给决策模型，然后继续处理同一批订单。[任务委托设计](https://gitcode.com/openJiuwen/computer-use/issues/5)

</details>

**桌面操作实录** · 视频待补充。

## 源码导览

MCP 和 DeepAgent 把 Agent 接到 ComputerUseEngine，Python 可以直接调用。原生驱动将操作送入 macOS、Windows 和 Linux。

![架构：外部 Agent 与 DeepAgent 经 MCP 调用 ComputerUseEngine，Python 应用直接调用 ComputerUseEngine，原生平台驱动操作桌面应用。](docs/assets/computer-use-engine-architecture.png)

<details>
<summary><strong>从哪个目录开始</strong></summary>

| 目录 | 内容 |
| :--- | :--- |
| [`computer_use_engine/`](computer_use_engine) | ComputerUseEngine：界面观察、目标解析与操作执行 |
| [`os_adapter/`](os_adapter) | 各平台的原生驱动与资源 |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP 工具、持久 Python 会话与结果交付 |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent 组装、模型配置与 CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | 验证、构建与平台准备 |

</details>

MCP 默认返回文字差异，减少重复上下文。在会话中调用 `computer.document("compile")`，可以了解如何发现、编写与验证可复用的应用方法。操作日志保存在 `~/.computer-use/logs`。

[构建与安装](docs/build-from-source.md) · [MCP 指南](docs/mcp.md) · [DeepAgent 指南](docs/deepagent.md) · [开发打包](PACKAGING.md)

## 特性树

特性树按任务分为 **6 大类、16 项能力**。主要包括应用与窗口管理、界面观察、输入操作、执行可视化、运行与接入、独立桌面。查看[能力总表](#能力总表)对比三端支持情况。

[查看完整特性树](docs/backend-feature-tree.md)

```text
CUA
├─ 找应用窗口
│  ├─ APP-01 应用发现与启动 → list_apps() / app(selector) → App.read()
│  ├─ APP-02 窗口目录选择 → App.read(window=...)
│  └─ APP-03 窗口关闭与重新打开 → 应用菜单、按钮或快捷键
├─ 看界面
│  ├─ OBS-01 无障碍树查询与处理 → read(view="tree") / read_text()
│  ├─ OBS-02 截图与坐标映射 → read(view="image") / watch() / point() / preview()
│  └─ OBS-03 OCR 与视觉引用 → read(view="both", visual="always") / VisualRef
├─ 输入操作
│  ├─ INPUT-01 模拟鼠标 → click() / scroll() / drag() / begin_drag()
│  ├─ INPUT-02 模拟键盘 → type_text() / paste() / press_key() / focus()
│  └─ INPUT-03 元素原生动作 → Element.perform_action() / open_menu()
├─ 执行可视化
│  ├─ SHOW-01 画中画 → window_preview() / PreviewStream
│  └─ SHOW-02 虚拟光标 → 自动显示，可用 COMPUTER_USE_POINTER=0 关闭
├─ 运行与接入
│  ├─ RUN-01 SDK → Computer / App / Element
│  ├─ RUN-02 MCP → computer_use / computer_use_reset
│  ├─ RUN-03 DeepAgent → computer-use-agent / ComputerUseToolkit
│  └─ RUN-04 插件 → 尚未提供独立插件包
└─ 独立桌面（仅 Windows）
   └─ DESK-01 独立桌面会话 → computer-use-mcp --desktop isolated
```

### 能力总表

✓ 支持　　— 暂不支持

<table>
  <thead>
    <tr>
      <th>大类</th>
      <th>ID / 子能力</th>
      <th>macOS</th>
      <th>Windows</th>
      <th>Linux</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td rowspan="3" align="center" valign="middle">找应用窗口</td>
      <td>APP-01 应用发现与启动</td>
      <td>✓ 查找已安装或正在运行的应用，按需后台启动</td>
      <td>✓ 列出有窗口的应用，按名称或标识查找并启动</td>
      <td>✓ 通过 AT-SPI 和 Gio 查找并启动应用，部分 <code>.desktop</code> 启动方式受限</td>
    </tr>
    <tr>
      <td>APP-02 窗口目录选择</td>
      <td>✓ 按应用或窗口操作，可用 <code>list_windows()</code> 列出窗口</td>
      <td>✓ 选择应用或窗口，可按完整标题匹配</td>
      <td>✓ 从 <code>App.read()</code> 返回的结果中选择窗口</td>
    </tr>
    <tr>
      <td>APP-03 窗口关闭与重新打开</td>
      <td>✓ 正常关窗，还可用 <code>App.reopen()</code> 请求后台重开</td>
      <td>✓ 关窗后可通过应用界面重新开窗</td>
      <td>✓ 使用应用提供的窗口动作，或在 X11 下操作界面</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">看界面</td>
      <td>OBS-01 无障碍树查询与处理</td>
      <td>✓ 通过 AX 查控件、读菜单和分页文本</td>
      <td>✓ 通过 UIA 读取应用公开的控件、菜单和文本</td>
      <td>✓ 通过 AT-SPI 读取，Wayland 下也可用</td>
    </tr>
    <tr>
      <td>OBS-02 截图与坐标映射</td>
      <td>✓ 截取应用、窗口或桌面，按图选点，持续观察指定窗口</td>
      <td>✓ 截取窗口或桌面，隐藏或最小化的窗口受限</td>
      <td>✓ X11 支持窗口和桌面截图、坐标映射</td>
    </tr>
    <tr>
      <td>OBS-03 OCR 与视觉引用</td>
      <td>✓ Vision 识字，按文字区域定位</td>
      <td>✓ 系统 OCR 识字，按文字区域定位</td>
      <td>— 无内置 OCR，可把 X11 截图交给视觉模型</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">输入操作</td>
      <td>INPUT-01 模拟鼠标</td>
      <td>✓ 点击、滚动、拖动，按住后可分步调整</td>
      <td>✓ 点击、滚动、拖动，按住后可分步调整</td>
      <td>✓ X11 支持点击、滚动和拖动，可按住鼠标分步调整</td>
    </tr>
    <tr>
      <td>INPUT-02 模拟键盘</td>
      <td>✓ 输入、替换、粘贴、按键和设置焦点</td>
      <td>✓ 输入、替换、粘贴、按键和设置焦点。粘贴后保留新的剪贴板内容</td>
      <td>✓ X11 支持按键和定向粘贴。应用提供 EditableText 时可直接编辑</td>
    </tr>
    <tr>
      <td>INPUT-03 元素原生动作</td>
      <td>✓ 执行 AX 控件和菜单动作</td>
      <td>✓ 执行 UIA 控件和菜单动作</td>
      <td>✓ 执行应用公开的 AT-SPI 动作，Wayland 下也可用</td>
    </tr>
    <tr>
      <td rowspan="2" align="center" valign="middle">执行可视化</td>
      <td>SHOW-01 画中画</td>
      <td>✓ 实时预览，可合成同一应用的多个窗口</td>
      <td>✓ 实时预览单个窗口</td>
      <td>— 无实时预览，可按需截取 X11 画面</td>
    </tr>
    <tr>
      <td>SHOW-02 虚拟光标</td>
      <td>✓ 显示指针、点击和拖动状态</td>
      <td>✓ 显示指针和操作位置</td>
      <td>— 暂不支持</td>
    </tr>
    <tr>
      <td rowspan="4" align="center" valign="middle">运行与接入</td>
      <td>RUN-01 SDK</td>
      <td colspan="3">✓ 通过 Python 操作应用、控件或整个桌面。</td>
    </tr>
    <tr>
      <td>RUN-02 MCP</td>
      <td colspan="3">✓ 多次调用共用一个 Python 会话，可按需重置。Linux 上的桌面操作需要图形会话。</td>
    </tr>
    <tr>
      <td>RUN-03 DeepAgent</td>
      <td colspan="3">✓ 运行参考 Agent，或将桌面工具接入已有 Agent。</td>
    </tr>
    <tr>
      <td>RUN-04 插件</td>
      <td colspan="3">— 暂未提供独立的宿主插件包。</td>
    </tr>
    <tr>
      <td rowspan="1" align="center" valign="middle">独立桌面</td>
      <td>DESK-01 独立桌面会话</td>
      <td>— 暂不支持</td>
      <td>✓ 在 Windows 子会话中执行并预览</td>
      <td>— 暂不支持</td>
    </tr>
  </tbody>
</table>

## Benchmark

openJiuwen CUA 支持自选模型。评测结果反映了模型、Agent 和可用工具的整体表现。

### OS-Omni v1

OS-Omni v1 共 300 项任务，六个平台各 48 项，另有 12 项跨设备任务。下表选取了[官方榜单](https://os-copilot.github.io/OS-Omni-Home/#leaderboard)中 4 个模型的成绩和人类参考成绩，最后一行为本项目实测结果。

| 评测对象 | 平均 | Windows | Linux | macOS | iOS | Android | Web | 跨设备 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Opus 5.5 | 68.5% | 62.5% | 85.4% | 54.2% | 41.7% | 81.3% | 70.8% | 83.3% |
| GPT-6-Astra | 66.1% | 66.7% | 89.6% | 50.0% | 33.3% | 77.1% | 87.5% | 58.3% |
| Gemini 4 | 58.6% | 58.3% | 95.8% | 39.6% | 18.8% | 66.7% | 81.3% | 50.0% |
| DeepSeek V4.1 Flash | 30.4% | 22.9% | 62.5% | 16.7% | 12.5% | 41.7% | 22.9% | 33.3% |
| Human Performance | 77.3% | 78.4% | 74.6% | 79.8% | 75.2% | 72.6% | 76.9% | 83.3% |
| **openJiuwen CUA w/ DeepSeek v4.1 Flash 1017** | — | **83.3%**<br>40/48 | **87.5%**<br>42/48 | **64.6%**<br>31/48 | **41.7%**<br>20/48 | Coming Soon | **81.3%**<br>39/48 | Coming Soon |

在单独的 macOS 评测中，openJiuwen CUA 搭配 Qwen4-35B-A3B，经 RSI 优化后完成了 **32/48 项任务（66.67%）**。

### OSWorld v1.0 · OSWorld-Verified

论文报告 **93.5%**。被评测的是由 **openJiuwen agent-core 与 Claude Opus 5** 组成的完整 Agent 系统。它在 Ubuntu 上运行 361 项任务，每项最多 100 次 GUI 操作。评测器允许部分得分，合计 **337.71 / 361 分**。[论文实验设置与结果](https://arxiv.org/html/2611.36988#S5)

## 参与贡献

欢迎通过 Issue 与 Pull Request 参与。提交前请确保：

1. 原生驱动改动附带可在本机编译通过的说明；
2. 引擎层改动不引入对任何智能体框架的依赖；
3. 新增行为有对应的单元测试或可复现的探针脚本。
4. 能力或平台支持范围有变化时，同步更新中英文 README 和[特性树详文](docs/backend-feature-tree.md)。

项目约定见 [AGENTS.md](AGENTS.md)。

## 开源许可证

本项目基于 [Apache License 2.0](LICENSE) 开源。

本产品仅作为流程编排工具，不包含 AI 模型能力；用户在连接 AI 模型用于特定业务场景时，需自行承担欧盟 AI 法案等相关合规义务。

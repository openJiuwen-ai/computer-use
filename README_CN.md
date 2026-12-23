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

**操作。** 沿着 `Computer → App → Element` 点击、输入、滚动与拖动。macOS 的 App / Element 操作优先使用后台或定向路线，减少前台干扰。

**确认。** 保留动作回执，再读取一次界面。输入已经派发、任务已经完成，是两件事。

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
| macOS 文字与麦克风输入 | **Jiuwen CUA** | [启动桌面悬浮窗](#jiuwen-cua-悬浮窗macos-13) |
| 文字任务与实时音视频输入 | **Qwen Omni Realtime** | [观察窗口与调用桌面工具](docs/realtime.md) |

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

### Jiuwen CUA 悬浮窗（macOS 13+）

悬浮窗、单条文字任务和 `computer-use-agent` 共用 ComputerUseAgent、openJiuwen Harness、模型配置和 MCP 工具。悬浮窗支持键盘输入与本机普通话听写。使用 Python 3.11～3.13，安装 Xcode 命令行工具后在仓库根目录运行下列命令。已有 Agent 配置时跳过初始化，直接使用原来的配置文件。

```zsh
uv sync --python 3.12 --no-dev --extra agent
uv run --no-sync computer-use-build
uv run --no-sync computer-use-agent --init-config
```

填写 `~/.computer-use/agent/config.json` 中的模型设置，然后任选一个入口。

```zsh
uv run --no-sync jiuwen-cua --desktop --config ~/.computer-use/agent/config.json
uv run --no-sync jiuwen-cua --case studio --text '预览作品'
```

首次启动会编译并签名悬浮窗。按系统提示为驱动授予辅助功能和屏幕录制权限，听写还需要麦克风和语音识别权限。离线听写不可用时仍可打字。

**看顶部标签确认模式。** `--desktop`、`--window` 和演示窗口从“普通模式”启动，`--realtime` 从“实时模式”启动。空闲且关麦后，点标签切换。后端检查通过才更新标签，两边的草稿分别保留。切换不会发送草稿、共享窗口或打开麦克风。需要双向切换时，请先按下方说明装好两组依赖并配置两种模型。

**连续语音默认开启。** 点击麦克风才开始收音。普通模式用 macOS 本机普通话听写，停顿约 1.2 秒后发送终稿。实时模式由本机先检测人声，再向 Omni 发送原始语音。

- 执行期间持续监听，每个完整语句自动追加到当前任务。在途操作继续执行。结果显示后再听 5 秒，期限内开始的语句可以说完。收到新结果后重新计时，无后续语音时自动关麦。纯文字任务默认不开麦。
- 关麦停止采集，已经发送的内容仍可能生效。悬浮窗不区分说话人，也不单独识别停止口令。**如需立即停止，按 Esc 或点停止按钮。** 已经派发的操作可能生效，请先核对。
- 普通模式下，关闭“连续语音”可单次听写。点 ✓ 关麦留稿，点 ↑ 发送并关麦。手动编辑草稿不会取消正在执行的任务。

**运行选项**

- `--desktop` 使用原有的桌面工具、脚本能力与输入权限，可跨应用执行。仅连接可信的模型服务。需要限制全局输入时在配置中设置 `"allow_global_input": false`。
- `--case studio` 打开海报工坊。省略模式时默认打开车谱，首次使用获取并校验 [Vega 车辆数据](https://github.com/vega/vega-datasets/blob/main/data/cars.json)。`--window 应用名 窗口标题` 绑定单一可见窗口。以上受限模式只允许按名称点击已观察到的唯一按钮，使用本地 MCP，禁用全局输入。
- `--text` 只执行一次，无需打开悬浮窗。也可通过 `./"Jiuwen CUA Live.command" --desktop` 启动。通用命令行 `computer-use-agent` 仍适用于 Windows 和 Linux。
- 通过 `--config` 指定与命令行相同的 JSON。百炼 Qwen4 可将 `model` 设为 `qwen4-35b-a3b`，按所在地域填写 OpenAI 兼容的 `api_base`，用环境变量 `API_KEY` 提供密钥。请勿将密钥写入仓库。原有 `QWEN_BASE_URL` 与 `QWEN_API_KEY` 只适用于显式配置的本机回环服务。

普通模式的原始音频留在本机。指令、对话历史和任务所需的工具结果（可能包含截图和窗口内容）会发送至模型服务。悬浮窗和单次任务默认启用 `continuous_observation`，也可在 Agent 配置中显式开启或关闭。本机预览仅提供变化提示，不作为点击成功凭据。预览不可用时沿用 SDK 按需读取。模型流用于展示进度，工具仍在完整调用确认后执行。

#### 可选的实时音视频模式

需要让模型直接理解语音时，设置同一业务空间的 `DASHSCOPE_WORKSPACE_ID` 和 `DASHSCOPE_API_KEY`。在上面同一个悬浮窗中启用实时模式，无需修改普通模式的配置。

```sh
uv sync --python 3.12 --no-dev --extra agent --extra realtime
uv run --no-sync jiuwen-cua --realtime
```

默认只观察、未共享窗口。共享窗口后，任务期间会发送所选画面。启用桌面操作后，仍由 ComputerUseAgent 和 Harness 调度本地工具，窗口选择仅限制画面共享范围。

后续语音通过原任务的实时连接发送，可能产生模型费用。旁人的说话也可能成为任务输入。演示和 `--window` 启动的面板切到实时模式时仅能观察。若以 `--realtime` 启动，切到普通模式后使用默认 Agent 配置和内置 MCP，禁用全局键鼠输入。[实时模式配置和验证](docs/realtime.md)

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
│  ├─ OBS-02 截图与坐标映射 → read(view="image") / point() / preview()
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
      <td>✓ 截取应用、窗口或桌面，按图选点</td>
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

Jiuwen CUA 支持自选模型。评测结果反映了模型、Agent 和可用工具的整体表现。

### OS-Omni v1

OS-Omni v1 共 300 项任务，六个平台各 48 项，另有 12 项跨设备任务。下表选取了[官方榜单](https://os-copilot.github.io/OS-Omni-Home/#leaderboard)中 4 个模型的成绩和人类参考成绩，最后一行为本项目实测结果。

| 评测对象 | 平均 | Windows | Linux | macOS | iOS | Android | Web | 跨设备 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Opus 5.5 | 68.5% | 62.5% | 85.4% | 54.2% | 41.7% | 81.3% | 70.8% | 83.3% |
| GPT-6-Astra | 66.1% | 66.7% | 89.6% | 50.0% | 33.3% | 77.1% | 87.5% | 58.3% |
| Gemini 4 | 58.6% | 58.3% | 95.8% | 39.6% | 18.8% | 66.7% | 81.3% | 50.0% |
| DeepSeek V4.1 Flash | 30.4% | 22.9% | 62.5% | 16.7% | 12.5% | 41.7% | 22.9% | 33.3% |
| Human Performance | 77.3% | 78.4% | 74.6% | 79.8% | 75.2% | 72.6% | 76.9% | 83.3% |
| **Jiuwen CUA w/ DeepSeek v4.1 Flash 1017** | — | **83.3%**<br>40/48 | **87.5%**<br>42/48 | **64.6%**<br>31/48 | **41.7%**<br>20/48 | Coming Soon | **81.3%**<br>39/48 | Coming Soon |

在单独的 macOS 评测中，Jiuwen CUA 搭配 Qwen4-35B-A3B，经 RSI 优化后完成了 **32/48 项任务（66.67%）**。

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

# CUA 能力树与三后端支持总表

Computer Use 包含桌面操作引擎、Agent 决策接入，以及应用方法编译与复用。本文按“用户要完成什么”组织为 **8 大类、25 项二级能力**：先用一张总表看完整能力，再沿能力树找到子能力和对应接口。完整签名、参数和实现证据见[接口树与三端清单](backend-api-matrix.md)。

核对基线：2026-12-11 拉取并固定的 `develop@8b0f140249913adae8bac49695523b919d53ba11`。本版补齐 Agent、模型交互与编译复用，按可完成的用户操作评价产品能力；专用方法是否实现仍在接口清单单独维护。本次没有修改运行时代码，也不表示完成了三端实机验收。

## 能力总表：共享能力与三后端支持

- **支持**：已有能够完成该项主要用途的实现
- **△ 核心能力有缺项**：同一项明确列出的主要能力中，仍有一部分没有实现。
- **— 尚无对应实现**：不能仅因存在同名声明、共享框架或可调用别的工具，就认定已经支持。

**桌面操作按三端比较；共享 Agent / Compile 能力合并平台列说明。** 共享表示同一套 Python 或上游框架接入逻辑，不是三个后端各自带一个模型。实际桌面动作仍受对应平台限制；宿主专用能力会明确标注是否接入默认 Agent。

Linux 的截图和模拟键鼠以 **X11** 的已有实现标为 ✓；这不表示 Wayland 也支持。Wayland 可用的无障碍读取、原生动作及合格文本编辑另行说明。表中的勾表示能力可用，不表示三端实现、接口选项和应用兼容性完全相同。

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
      <td>✓ 可发现已安装应用和运行实例，并按需后台启动。</td>
      <td>✓ 可发现有运行窗口的应用；指定名称或标识时，还会查找安装入口并尝试启动。</td>
      <td>✓ 通过 AT-SPI/Gio 发现和启动应用，X11 补充窗口信息；部分 <code>.desktop</code> 启动形式尚不支持。</td>
    </tr>
    <tr>
      <td>APP-02 窗口目录选择</td>
      <td>✓ 支持应用/窗口范围，并提供专用 <code>list_windows()</code> 目录。</td>
      <td>✓ 支持应用/窗口范围及精确标题选窗；没有专用 <code>list_windows()</code>。</td>
      <td>✓ 可从应用观察中选择窗口范围；没有专用 <code>list_windows()</code> 或精确标题选窗入口。</td>
    </tr>
    <tr>
      <td>APP-03 窗口关闭与重新打开</td>
      <td>✓ 支持正常关窗与界面重新开窗；另有 <code>App.reopen()</code> 后台重开扩展。</td>
      <td>✓ 支持正常关窗及应用提供的重新开窗流程；没有统一的后台 <code>reopen()</code> 合同。</td>
      <td>✓ 可通过应用公开的关闭、新窗动作或 X11 界面操作完成；没有专用 <code>App.close_window()</code> / <code>App.reopen()</code> 实现。</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">看界面</td>
      <td>OBS-01 无障碍树查询与处理</td>
      <td>✓ 通过 AX 读取结构、查询控件，并读取文本、菜单和分页内容。</td>
      <td>✓ 通过 UIA 完成相应读取与查询；内容取决于应用公开的信息。</td>
      <td>✓ 通过 AT-SPI 完成相应读取与查询；Wayland 下也可使用应用公开的无障碍信息。</td>
    </tr>
    <tr>
      <td>OBS-02 截图与坐标映射</td>
      <td>✓ 支持窗口、应用及桌面取像，并将图片位置映射到操作目标。</td>
      <td>✓ 支持窗口与桌面取像及坐标映射；隐藏、最小化等状态存在限制。</td>
      <td>✓ X11 支持窗口与桌面取像及坐标映射；Wayland 无通用取像实现。</td>
    </tr>
    <tr>
      <td>OBS-03 OCR 与视觉引用</td>
      <td>✓ 使用 Vision 识字，并为有效文字区域建立 <code>VisualRef</code>。</td>
      <td>✓ 使用系统 OCR 识字，并为有效文字区域建立 <code>VisualRef</code>。</td>
      <td>— 没有内置 OCR 来源；X11 截图仍可交给支持图片输入的模型理解。</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">输入操作</td>
      <td>INPUT-01 模拟鼠标</td>
      <td>✓ 支持点击、滚动、一次性拖动和跨调用持按调整。</td>
      <td>✓ 支持点击、滚动、一次性拖动和跨调用持按调整。</td>
      <td>✓ X11 支持上述鼠标操作，包括全局与窗口定向持按；Wayland 无通用模拟鼠标路线。</td>
    </tr>
    <tr>
      <td>INPUT-02 模拟键盘</td>
      <td>✓ 支持文本输入/替换、粘贴、按键和焦点准备。</td>
      <td>✓ 支持文本输入/替换、粘贴、按键和焦点准备；粘贴后保留新的剪贴板内容。</td>
      <td>✓ X11 支持模拟键盘和对象粘贴；没有全局 <code>Computer.paste()</code>。应用提供 EditableText 时也可直接编辑文本。</td>
    </tr>
    <tr>
      <td>INPUT-04 元素原生动作</td>
      <td>✓ 调用控件公开的 AX 动作及菜单动作。</td>
      <td>✓ 调用控件公开的 UIA 动作及菜单动作。</td>
      <td>✓ 调用控件公开的 AT-SPI Action；合格动作在 Wayland 下也可使用。</td>
    </tr>
    <tr>
      <td rowspan="5" align="center" valign="middle">任务决策与模型交互</td>
      <td>DEC-01 决策与执行循环</td>
      <td colspan="3">✓ 共享 Agent 能力：接收自然语言任务，循环观察、决策、调用工具、接收反馈；通过 DeepAgent 承接模型循环。</td>
    </tr>
    <tr>
      <td>DEC-02 模型交互与上下文</td>
      <td colspan="3">✓ 共享模型接入、文字/图片交付、多轮续接、历史整理和上下文压缩；实际模型需支持图片及工具调用。</td>
    </tr>
    <tr>
      <td>DEC-03 结果核对与反馈调整</td>
      <td colspan="3">✓ 根据回执、观察与错误向模型提示重新核对或调整；CLI 另有特定模型传输故障的有界重试。不代表自动确认业务成功。</td>
    </tr>
    <tr>
      <td>DEC-04 多路径选择</td>
      <td colspan="3">✓ 可选共享路由：从已注册 API、CLI、SDK 模板与 GUI 兜底中选择；需配置和登记路径，不自动发现任意应用 API。</td>
    </tr>
    <tr>
      <td>DEC-05 用户介入与任务停止</td>
      <td>✓ 可选检测用户活动，在下一次桌面工具派发前等待并要求重新观察；支持任务取消与清理。</td>
      <td>✓ 使用同一协作机制及 Windows 活动探针；不承诺即时抢占所有在途输入。</td>
      <td>✓ X11 可检测用户活动；Wayland 无同等活动探针。共享任务取消/清理仍有入口。</td>
    </tr>
    <tr>
      <td rowspan="4" align="center" valign="middle">编译与经验复用</td>
      <td>CMP-01 编写与绑定应用方法</td>
      <td colspan="3">✓ 共享 Compile 能力：将已探索流程整理为有业务参数的同步 App 子类方法，并绑定目标应用。</td>
    </tr>
    <tr>
      <td>CMP-02 验证、发布与回退</td>
      <td colspan="3">✓ 使用独立 UI / 文件结果检查验证方法，发布固定源码版本，并可切回旧版本；检查规则由调用方提供。</td>
    </tr>
    <tr>
      <td>CMP-03 发现与复用已发布方法</td>
      <td colspan="3">✓ 按系统与应用标识发现经验，SDK / MCP 复用已发布方法；不保证一次编写就跨平台通用。</td>
    </tr>
    <tr>
      <td>CMP-04 工作区程序准入与执行</td>
      <td colspan="3">✓ 共享宿主程序库：程序合同、证据准入、分步执行与独立验收。需要宿主显式集成，默认 Agent / MCP / Compile 尚未接入。</td>
    </tr>
    <tr>
      <td rowspan="2" align="center" valign="middle">执行可视化</td>
      <td>SHOW-01 画中画</td>
      <td>✓ 可持续预览目标窗口，支持应用多窗合成。</td>
      <td>✓ 可持续预览目标窗口，没有同款应用多窗合成预览。</td>
      <td>— 没有原生连续预览帧源；仍可按需读取 X11 截图。</td>
    </tr>
    <tr>
      <td>SHOW-02 虚拟光标</td>
      <td>✓ 展示 Agent 的指针、点击及拖动状态。</td>
      <td>✓ 展示 Agent 的指针与操作位置。</td>
      <td>— 没有同类原生虚拟光标。</td>
    </tr>
    <tr>
      <td rowspan="4" align="center" valign="middle">运行与接入</td>
      <td>RUN-01 SDK</td>
      <td>✓ 共享 Python SDK，支持应用方法保存与复用。</td>
      <td>✓ 使用同一 SDK 与经验库框架。</td>
      <td>✓ 使用同一 SDK 与经验库框架；执行范围取决于本端能力。</td>
    </tr>
    <tr>
      <td>RUN-02 MCP</td>
      <td>✓ 两个通用工具及持久 Python 执行环境。</td>
      <td>✓ 使用同一 MCP 接入。</td>
      <td>✓ 使用同一 MCP 接入；桌面操作需要相应图形会话。</td>
    </tr>
    <tr>
      <td>RUN-03 DeepAgent</td>
      <td>✓ 提供参考 Agent、Toolkit 和命令行入口。</td>
      <td>✓ 使用同一参考 Agent 装配层。</td>
      <td>✓ 使用同一参考 Agent 装配层；具体操作受后端范围限制。</td>
    </tr>
    <tr>
      <td>RUN-04 插件</td>
      <td>— 未交付独立宿主插件包；已有 Skill 指引，见下文。</td>
      <td>— 未交付独立宿主插件包；已有 Skill 指引，见下文。</td>
      <td>— 未交付独立宿主插件包；已有 Skill 指引，见下文。</td>
    </tr>
    <tr>
      <td rowspan="1" align="center" valign="middle">独立桌面</td>
      <td>DESK-01 独立桌面会话</td>
      <td>— 没有对应入口。</td>
      <td>✓ 支持 Windows child session，可在独立交互会话中执行并预览。</td>
      <td>— 没有对应入口；Linux 会话 launcher 不等于创建独立桌面。</td>
    </tr>
  </tbody>
</table>

## 从任务到执行与复用

```mermaid
flowchart TD
    U[用户任务] --> D[DEC：模型交互与决策循环]
    D -->|选择并调用| E[APP / OBS / INPUT：三端桌面执行]
    E -->|界面、回执与结果反馈| D
    D -->|查找并调用| L[CMP-03：已发布应用方法]
    L --> E
    U -->|明确要求保存或修订流程| C[CMP-01 / 02：编写、验证、发布]
    C --> L
    D -->|核对目标后| R[向用户交付结果]
```

SDK / MCP / DeepAgent 是接入方式；上图展示通过参考 Agent 使用这些能力时的关系。CMP-04 工作区程序库需要宿主单独接入，不在这条默认循环里。图中的“核对目标”仍由模型与实际结果检查完成，不代表系统自动保证任务成功。

## 特性树：从用户能力找到接口

下层只拆成容易理解的动作组，不继续展开操作系统机制。`Computer` 表示桌面入口，`App` 表示选定应用，`Element` 表示无障碍控件；`gesture` 是 `begin_drag()` 返回的 `DragGesture`。树中为便于阅读省略部分参数，平台差异以总表和下文说明为准。

```text
CUA
├─ 找应用窗口（Application / Window）
│  ├─ APP-01 应用发现与启动
│  │  ├─ 发现应用 → Computer.list_apps()
│  │  └─ 选择应用、按需启动 → Computer.app(selector) → App.read()
│  ├─ APP-02 窗口目录选择（Window scope）
│  │  ├─ 查看窗口候选 → App.read()；Computer.list_windows(app_name=...)〔macOS〕
│  │  └─ 选定窗口范围 → App.read(window=...) / App.element(..., window=...)
│  │                     Computer.app(window_title=...)〔Windows〕
│  └─ APP-03 窗口关闭与重新打开
│     ├─ 关闭或新建窗口 → Element.click() / perform_action() / App.click() / press_key()
│     ├─ 未运行应用按需启动 → Computer.app(selector) → App.read()
│     └─ 专用扩展 → App.close_window(window)〔macOS / Windows〕；App.reopen()〔macOS 后台重开〕
├─ 看界面（Observation）
│  ├─ OBS-01 无障碍树查询与处理（Accessibility tree）
│  │  ├─ 读取结构、查找控件 → App.read(view="tree") / App.element(...) / Element.read()
│  │  ├─ 读取文本与分页内容 → Element.read_text(cursor=..., length=...) / Element.read(cursor=...)
│  │  └─ 读取菜单 → App.read(view="tree", menu_path=[...])
│  ├─ OBS-02 截图与坐标映射（Screenshot / Capture）
│  │  ├─ 获取应用、窗口或桌面图像 → App.read(view="image"或"both", window=...) / Computer.read()
│  │  └─ 将图中位置转为目标 → App.point(...) / Computer.point(...) → Target
│  └─ OBS-03 OCR 与视觉引用（OCR / VisualRef）
│     ├─ 识别图中文字 → App.read(view="image"或"both", visual="always")
│     └─ 引用并操作文字区域 → App.element(VisualRef(n)) → VisualElement.click() / scroll()
├─ 输入操作（Input / Actions）
│  ├─ INPUT-01 模拟鼠标
│  │  ├─ 点击 → Computer.click() / App.click() / Element.click()；ClickOption
│  │  ├─ 滚动 → Computer.scroll() / App.scroll() / Element.scroll()
│  │  ├─ 一次性拖动 → Computer.drag() / App.drag()
│  │  └─ 持按、分段调整与松开 → Computer.begin_drag() / App.begin_drag()
│  │                            gesture.move_to() / move_and_observe() / status() / release()
│  ├─ INPUT-02 模拟键盘（Keyboard / Focus）
│  │  ├─ 输入与替换文本 → Computer.type_text() / App.type_text() / Element.type_text(replace=...)
│  │  ├─ 粘贴文本 → Computer.paste()〔macOS / Windows〕 / App.paste() / Element.paste()
│  │  └─ 发送按键与设置焦点 → Computer.press_key() / App.press_key() / Element.press_key() / Element.focus()
│  └─ INPUT-04 元素原生动作（Native actions）→ Element.perform_action(action) / Element.open_menu()
├─ 任务决策与模型交互（Agent / Decision loop）
│  ├─ DEC-01 决策与执行循环
│  │  ├─ 接收任务、循环执行 → ComputerUseAgent.invoke() / stream()〔承接 DeepAgent〕
│  │  └─ 多轮续接与循环边界 → conversation_id / session；AgentConfig(max_iterations=...)
│  ├─ DEC-02 模型交互与上下文
│  │  ├─ 模型接入、图文反馈 → create_agent(model)；ComputerUseToolkit.call() 的结果交付
│  │  └─ 历史整理与上下文压缩 → 自动历史处理；ComputerUseAgent.compact() / CLI /compact
│  ├─ DEC-03 结果核对与反馈调整
│  │  ├─ 不确定结果、重复失败与静帧提示 → Toolkit / ComputerUseRail 内部反馈处理
│  │  └─ 模型传输重试 → CLI 模型构建时安装有界重试；非通用桌面动作重放
│  ├─ DEC-04 多路径选择
│  │  ├─ 配置可用执行路径 → RoutingConfig / PathRegistry / API、CLI、SDK 模板
│  │  └─ 选路、执行与验证 → ComputerUseToolkit.route_task(...)；可选 route_task 工具
│  └─ DEC-05 用户介入与任务停止 → AgentConfig(pause_on_user_input=True) / 任务取消 / agent.close() / toolkit.close() / toolkit.reset()
├─ 编译与经验复用（Compile / Experience）
│  ├─ CMP-01 编写与绑定应用方法
│  │  ├─ 获取指引、创建可编辑方法 → Computer.document("compile")；python -m computer_use.compile path
│  │  └─ 绑定应用子类 → Computer.app(..., app_class=...) / Subclass.from_app(app)
│  ├─ CMP-02 验证、发布与回退 → python -m computer_use.compile verify / publish / rollback
│  ├─ CMP-03 发现与复用已发布方法 → ExperienceLibrary.mentioned() / library(app_id) / Computer(app_provider=...)
│  │                                   MCP 资源 computer-use://experience/catalog{?text}
│  └─ CMP-04 工作区程序准入与执行〔宿主显式集成〕
│     ├─ 程序合同与校验 → computer_use.programs.artifact.Artifact.read(...)
│     ├─ 证据准入与撤销 → computer_use.programs.admission.Registry
│     └─ 分步执行与独立验收 → computer_use.programs.pipeline.execute(...) / model.conclude(...)
├─ 执行可视化（Execution visibility）
│  ├─ SHOW-01 画中画（Preview）→ window_preview(computer) / PreviewStream / ComputerUsePreview.mount(...)
│  └─ SHOW-02 虚拟光标 → 随指针操作展示；无独立公开光标控制 API
├─ 运行与接入（Runtime / Integration）
│  ├─ RUN-01 SDK
│  │  ├─ Python 直接调用 → Computer / App / Element
│  │  └─ 接入经验库 → Computer(app_provider=...)〔方法生命周期见 CMP〕
│  ├─ RUN-02 MCP
│  │  ├─ 启动服务 → computer-use-mcp
│  │  └─ Agent 调用 → computer_use / computer_use_reset
│  ├─ RUN-03 DeepAgent
│  │  ├─ 创建并运行 Agent → create_agent() / ComputerUseAgent.invoke() / stream()
│  │  └─ 接入已有 Agent 或命令行 → ComputerUseToolkit / computer-use-agent
│  └─ RUN-04 插件 → 独立宿主插件包尚未交付；现有 compile-app Skill 不等同于插件成品
└─ 独立桌面（Isolated desktop）〔仅 Windows〕
   └─ DESK-01 独立桌面会话（Windows child session）
      ├─ 启动独立执行与预览 → computer-use-mcp --desktop isolated
      └─ 配置与管理 → computer-use-isolated setup / enroll / status / clean
```

## 找应用窗口（Application / Window）

### APP-01 应用发现与启动

这一项回答“我要操作哪个应用，它还没运行时能不能打开”。`Computer.list_apps()` 列出当前后端能发现的应用；`Computer.app(selector)` 创建指向所选应用的 `App` 对象；首次显式调用普通 `App.read()` 时，SDK 解析运行实例并按需启动。取得 `App` 对象不等于程序已经启动，也不能推断所有输入方法都会自动启动应用。

例如“把文字填进记事本”：先选择记事本，再读取它的界面；没运行时尝试启动。Windows 的应用目录主要来自运行窗口，但指定名称后还会另外查找安装入口，因此“列表没列出”不代表“一定启动不了”。Linux 的应用发现和启动也有实现，只是部分 `.desktop` 启动形式尚未覆盖。这些差异保留在说明中，三端均按基本支持标为 ✓。

### APP-02 窗口目录选择（Window scope）

这一项回答“同一个应用开了好几个窗口，本次操作哪一个”。先通过 `App.read()` 查看应用公开的窗口候选，再把观察得到的窗口引用传给 `window=`，限定本次读取、定位或输入的范围。窗口引用来自实际观察，不能猜一个编号。

例如编辑器同时打开“本月报告”和“上月报告”，应选择“本月报告”的窗口，而不是默认操作当前前台窗口。macOS 的 `Computer.list_windows(app_name=...)` 提供专门的窗口元信息目录；Windows 的 `Computer.app(window_title=...)` 支持精确标题选窗。Linux 没有这两个专用入口，但仍能使用应用观察提供的窗口范围，所以这一项也标为 ✓。`window=` 是相关方法的参数，不是一个独立的 `select_window()` 接口。

### APP-03 窗口关闭与重新打开

**这一项按用户能否完成操作评价，三端均标支持。** 专用 `App.close_window()` 或 `App.reopen()` 不存在，不代表 Agent 无法通过应用界面完成关窗、新建窗口或再次打开应用。

- **正常关窗**：macOS / Windows 有 `App.close_window(window)` 专用入口；Linux 可以用 `Element.click()` / `perform_action(action)` 操作应用公开的关闭入口，X11 下还可用截图点击或 `press_key()` 执行应用支持的关窗操作。Windows 同样可走这些界面路径。
- **重新打开窗口**：运行中的应用如果提供“新建窗口”等菜单、按钮或快捷键，可以通过现有点击、原生动作或按键接口操作。如果应用已经退出，可按 APP-01 的启动路径重新打开。实际入口由应用提供，快捷键应按当前应用确认。
- **后台重开原运行实例**：macOS 另有 `App.reopen()` 扩展；Windows / Linux 没有同等统一合同。能通过界面再开一窗，不代表一定保持后台、复用原实例或不抢前台，因此不能将三端普通开窗都描述为“后台 reopen”。

例如在 Linux 编辑器中点击“关闭”，如果出现保存确认，就继续按任务要求处理；窗口关掉后，进程是否退出由应用决定。要再开文档，使用该应用的新窗口入口，或在应用退出后重新启动。不是“开了就永远关不了”，也不需要为普通关窗先实现一个同名 SDK 方法。

关闭窗口、退出进程和关闭 SDK 会话是三件事。退出应用应操作应用提供的“退出”入口；没有公开的通用 `App.quit()` / `terminate()`。`Computer.close()` 只关闭 SDK 会话，不表示退出所有应用。输入已派发也不保证窗口已消失，应检查保存确认和后续状态。

`App.read()` 的按需启动也不是通用的无窗口恢复器：已经识别为运行中的应用，即使暂时没有可发现窗口，也不会仅因窗口列表为空就自动执行 reopen。Windows 运行目录主要来自窗口，按名称另查安装入口有时会进入启动路径，但这仍不保证后台唤醒原实例。专用接口缺口继续在接口清单 A-03 / A-04 如实维护。

依据：[公开声明](../computer_use_engine/__init__.pyi)、[应用目录](../computer_use_engine/interaction/read/acquisition/directory)、[关窗实现](../computer_use_engine/interaction/write/request/passes/resolve_window_close.py)、[重开实现](../computer_use_engine/interaction/application_reopen.py)。已有测试入口：[应用启动](../tests/regression/compatibility/test_application_launch_contract.py)、[窗口目录](../tests/regression/test_compat_window_catalogue.py)、[关窗](../tests/regression/test_close_window.py)。

## 看界面（Observation）

### OBS-01 无障碍树查询与处理（Accessibility tree）

无障碍树是应用主动公开的界面结构，例如按钮名称、输入框内容、控件角色及父子关系。三端分别使用 macOS AX、Windows UI Automation（UIA）和 Linux AT-SPI。应用若只画了一张自定义画布，树中可能没有画布里的每个按钮，此时可结合截图定位。

下面三组属于同一项观察能力：

- **结构与控件查询**：`App.read(view="tree")` 读取概览；`App.element(...)` 按名称、路径或观察所得引用定位；`Element.read()` 继续读取所选对象。比如先找“用户名”输入框，再看其当前内容。
- **文本与分页读取**：`Element.read_text(length=..., cursor=...)` 读取长文本；`Element.read(cursor=...)` 续读对象内容。使用返回的续读位置分批获取数据；这里的“分页”不是自动翻 PDF 页面，也不是滚动屏幕。`Observation.read_details(...)` 则分页查看已经保留的详情，不重新读取原生界面。
- **菜单读取**：`App.read(view="tree", menu_path=[...])` 读取菜单及选项，例如查看“文件”菜单里有没有“另存为”。macOS 有专用菜单发现路径；Windows / Linux 读取应用通过 UIA / AT-SPI 公开的菜单源。打开或执行菜单属于 INPUT-04。

三端都有上述基本读取路径，按 ✓ 维护；应用公开内容的完整程度、菜单是否暴露、文本能否续读，在使用说明中保留，不再统一标为 △。

### OBS-02 截图与坐标映射（Screenshot / Capture）

截图回答“实际画面长什么样”：`App.read(view="image")` 获取应用画面，配合 `window=` 限定窗口；`view="both"` 同时获取树和图；`Computer.read()` 可获取桌面观察。`App.point(...)` / `Computer.point(...)` 把最近交付图片中的位置转为保留图像绑定的 `Target`，供后续点击或拖动使用。

例如在图片里找到画布上的图形，再用 `App.point((x, y))` 表达那个位置。SDK 根据取像时记录的窗口、缩放和坐标映射执行操作，不要求调用方自行换算显示缩放。macOS 指定窗口共享授权只覆盖获准窗口，完整桌面取像另需录屏权限；Windows 隐藏/最小化状态、Linux X11 窗口状态及 Composite 能力也影响取像。这些是使用条件，不否定基本截图能力。

**坐标检查不等于每次操作前重新截图。** 派发前会检查原窗口身份和几何等条件；某些仅平移的窗口可沿用原图映射，尺寸或目标变化可能要求重新读取。同尺寸窗口内部按钮位置变了，并不保证被这些检查发现。需要根据新画面决策时，应显式读取，或者使用持按拖动的 `move_and_observe()`；拿到新图后仍由 Agent 决定下一步。

### OBS-03 OCR 与视觉引用（OCR / VisualRef）

OCR（光学字符识别）把图上的文字和文字框位置读出来。`App.read(view="image", visual="always")` 或 `App.read(view="both", visual="always")` 可请求识别，macOS 使用 Vision，Windows 使用系统 OCR。默认读取不会给每张截图都做 OCR；Linux 当前没有内置 OCR 数据来源。

`VisualRef` 可以理解为“**这张截图里的文字区域书签**”。例如自绘工具栏没有公开“导出”按钮，但 OCR 识别到了“导出”文字及矩形位置，SDK 就可以为该区域建立视觉引用，再通过 `App.element(VisualRef(n))` 取得 `VisualElement` 并点击。`VisualElement` 还提供 `scroll()`、`read_text()` 和 `target`，但没有输入框编辑、焦点或原生动作语义；`read_text()` 读取的是捕获时的 OCR 文字，不重新识字。

“同帧”指文字与文字框位置属于对应的同一次取像，不需要用户另行提供证明材料。只有截图、没有有效文字位置时，不会凭空生成视觉引用；已被无障碍树覆盖的名称也可能去重。

**视觉引用不是永久控件 ID，也不是屏幕变化监视器。** 显式 `App.read()` 会先清除该 App 保存的视觉索引，再按本次结果重建；已保存的 `VisualElement` 在点击、滚动或生成目标前，会核对其取像标识与 App 当前记录是否匹配。`VisualRef(n)` 本身只有编号，重新解析旧编号可能得到新画面中的另一个区域。实际屏幕变化或自动写后观察，并不保证同步更新这个 App 的视觉记录；应依据新观察重新定位，不能把帧检查理解为“任何内容变化都能自动拦截”。

依据：[读管线](../computer_use_engine/interaction/read)、[坐标目标](../computer_use_engine/client/targets.py)、[视觉索引](../computer_use_engine/visual/index.py)、[视觉对象](../computer_use_engine/client/visual.py)、[App 读取](../computer_use_engine/client/computer.py)。已有测试入口：[文本分页](../tests/regression/test_text_cursors.py)、[取像范围](../tests/unit_tests/test_visual_capture_scope.py)、[视觉索引](../tests/unit_tests/test_visual_index.py)。

## 输入操作（Input / Actions）

这里按用户熟悉的“鼠标、键盘、控件动作”分类。`Computer` 的直接输入作用于系统桌面或当前键盘接收者；`App` / `Element` 保留指定应用或控件目标。对象入口并不保证三端所有动作都完全后台执行。

### INPUT-01 模拟鼠标

- **点击**：`Computer.click()` / `App.click()` / `Element.click()`，配合 `ClickOption(button=..., count=...)` 表达左键、右键、中键及单击/双击。例如点击画布位置或已定位的按钮。元素入口可能使用合格的原生动作，不要求每次都移动系统鼠标。
- **滚动**：`Computer.scroll()` / `App.scroll()` / `Element.scroll()`。例如滚动列表或画布；对象滚动与指定坐标的滚轮路线不同，能否滚动取决于目标实际提供的能力。
- **一次性拖动**：`Computer.drag()` / `App.drag()` 一次完成按下、移动、松开。例如把文件从一个位置拖到另一个位置；驱动内部的多次插值不等于模型看图后重新决策。
- **持按与分段调整**：`Computer.begin_drag()` / `App.begin_drag()` 先按住，再通过 `DragGesture.move_to()` 移动，或 `move_and_observe()` 移动并取得新图和状态，最后 `release()` 松开。`status()` 只查询手势状态。例如拖动图形后发现还差一点，下一轮继续向左微调。

三端都支持上述基本操作，包括持按期间观察后继续调整；Linux 限 X11。全局持按控制系统鼠标，App 持按持续定向到原应用、原窗口，Windows 使用原窗口消息，X11 使用 XSendEvent。窗口定向事件减少与真实鼠标的竞争，但控件仍须接受该类事件；不支持时不会暗中改成全局输入。

持按手势有总期限，移动不会续期；正常完成应显式 `release()`，上下文退出及驱动清理机制负责配对结束。`move_and_observe()` 不会自动判断是否对齐，也不自动松开。更详细的坐标与应用条件见[窗口定向分段拖动](app-drag.md)。这些内容属于模拟鼠标的拖动子能力，不再另立“拖动中调整”大类。

### INPUT-02 模拟键盘（Keyboard / Focus）

- **文本输入与替换**：`Computer.type_text()` / `App.type_text()` / `Element.type_text()`；元素入口的 `replace=True` 表达替换已有文本。例如把搜索框的旧关键词改成新关键词，与在文档末尾追加文字是不同意图。`type_text()` 用于单行文字；含换行、Tab 的文本使用 `paste()`。
- **粘贴**：`App.paste()` / `Element.paste()` 在三端都有实现路径，Linux 需要 X11 及相应剪贴板条件；全局 `Computer.paste()` 仅 macOS / Windows 支持。Windows 粘贴后保留新的剪贴板内容，不能宣称三端都会恢复原剪贴板。
- **按键与焦点**：`Computer.press_key()` / `App.press_key()` / `Element.press_key()` 发送 Enter、Tab 或组合键；`Element.focus()` 选择键盘接收目标。例如 Enter 在搜索框里可能提交搜索，在正文里则可能换行。普通对象输入也会做必要的接收者准备，不要求每次都先调用 `focus()`。

这些接口表达输入意图，底层可采用合格的控件编辑、定向输入或系统键盘路线。Linux 的通用模拟按键需要 X11；应用提供 AT-SPI EditableText 时，Wayland 下也可能直接编辑文本，不能据此推断完整模拟键盘已支持。

### INPUT-04 元素原生动作（Native actions）

`Element.perform_action(action)` 调用目标实际公开的动作，如“展开”“选中”“调用”；`Element.open_menu()` 请求目标提供的菜单动作。例如展开下拉列表时，可以直接调用应用公开的动作，无需先猜图片坐标。

三端分别使用 AX / UIA / AT-SPI 的动作机制。动作名称来自当前观察，不能照抄另一个后端的名称；“原生动作”也不表示能任意调用应用内部 API。保留 `INPUT-04` 编号，方便与上一版的原生动作条目对应。

依据：[公共输入与手势](../computer_use_engine/client/computer.py)、[写入选路](../computer_use_engine/interaction/write/routes/selection)、[Mac Control](../os_adapter/macos/Sources/Control)、[Windows Control](../os_adapter/windows/Sources/Control)、[Linux Control](../os_adapter/linux/src/computer_use_linux/control)。已有测试入口：[文本输入](../tests/regression/test_text_qualification_boundaries.py)、[原生动作](../tests/regression/test_linux_explicit_actions.py)、[拖动反馈](../tests/regression/test_drag_feedback.py)、[App 持按](../tests/regression/test_app_held_drag.py)。

## 任务决策与模型交互（Agent / Decision loop）

这一层回答“收到一句话任务后，谁决定下一步，怎样把界面反馈交给模型”。桌面引擎提供观察与动作，`computer_use_agent` 组装模型、工具、提示和反馈处理，主模型循环由上游 `openjiuwen.harness.DeepAgent` 承接。

### DEC-01 决策与执行循环

通过 `ComputerUseAgent.invoke()` / `stream()` 提交自然语言任务，Agent 循环进行“观察界面—决定步骤—调用工具—接收反馈”，直到模型给出结果或达到停止条件。`conversation_id` / `session` 用于续接同一对话，`AgentConfig.max_iterations` 限制迭代，桌面工具按串行方式调用。

例如“把本月报表导出到指定目录”，模型可以先找应用和窗口，再读界面、调用操作、查看结果，必要时决定下一步。`computer_use` 一次执行的 Python 代码内部可以包含多个动作；不会在每个语句之间自动插入一次模型思考。

这里的 **decisions 指决策循环**。当前基线没有独立的 `Decisions` 公开类、模型端点或 `computer_use_engine.decisions` 模块，不能把旧实验分支的接口写成当前能力。公开入口仍是参考 Agent / Toolkit；接入其他 Agent 时，其模型循环由对应宿主负责。

### DEC-02 模型交互与上下文

- **模型接入与图文交付**：`create_agent(model)` 接收 openJiuwen `Model`；CLI 可配置模型、服务地址、provider 和请求参数。Toolkit 将界面文字、截图及动作关联信息交给模型；实际模型需要支持图片输入与工具调用。
- **多轮上下文管理**：按观察范围整理无障碍树与截图，复用相同范围的相同图片，裁剪旧工具图片及过长历史文字；结合上游 `DialogueCompressor` 压缩对话。`ComputerUseAgent.compact()` 或 CLI `/compact` 可显式压缩，保留 MCP Python 会话。

例如任务进行了几十步，不必一直携带每一轮的完整树和所有旧截图；保留当前判断需要的观察和摘要。这是上下文管理，不等于自动记住用户所有历史任务。具体阈值属于实现细节，不能视为所有模型都满足同一个硬 token 上限。

### DEC-03 结果核对与反馈调整

这一项回答“动作返回以后，模型如何避免把派发成功当作事情已经办成”。Toolkit 根据实际回执区分未派发、可能已有影响、已派发但未确认等情况；Rail 对重复失败、同一观察范围的动作后图片没有变化等情况提供提示，要求重新观察或调整操作。

例如“点击保存”已经派发，但结果不明确，下一步应检查保存状态或产物，而不是直接再点击一次。这里提供的是结果信息、提示和模型决策支持，**不保证模型一定按提示行动，也不自动证明业务成功**；图片相同也不能证明其他窗口或后台没有发生变化。

CLI 创建模型时还安装了有界传输重试：只处理尚未产生首个输出片段时的特定传输故障。它不是任意错误重试，更不是重新执行桌面动作；直接使用 `create_agent(model)` 不会自动安装这一 CLI 包装。

### DEC-04 多路径选择

通过 `RoutingConfig` 配置和 `PathRegistry` 登记可用路径，`ComputerUseToolkit.route_task(...)` 从合格路径中选择并调用，也可在启用路由后向模型暴露 `route_task` 工具。可以利用 API、CLI 或 SDK 代码模板完成已有流程；没有合适路径时，可选择继续 GUI 探索。

例如同一项导出任务，宿主已登记了命令行导出路径，就可以先判断它是否适用，再执行并验证结果；不能假设所有软件都被自动发现了可用 API。SDK 模板是一种执行形式，源码的 `PathKind` 仍只有 API / CLI / GUI，不能杜撰 `PathKind.SDK`。

路由支持调用方提供 `subtasks` 和选择候选，但并不自带把任意自然语言任务自动分解成完整计划的能力。选择 GUI fallback 只表示“下一步交给模型继续 GUI 操作”，尚未执行 GUI 任务；`routing_status=completed` 也不等于业务成功。路径指标记账不是自动生成 App 方法，路由注册表与编译经验库仍是不同机制。

### DEC-05 用户介入与任务停止

`AgentConfig(pause_on_user_input=True)` 启用可选的人机协作：在下一次 `computer_use` 调用派发前检查用户活动，需要时等待，并要求模型重新观察；不会等待完毕后直接把旧代码发出去。macOS / Windows 有活动探针，Linux 限 X11，Wayland 无同等探针。

例如用户中途切换了文档，Agent 应根据新的界面继续判断。这不是随时抢占全部在途输入，也不自动暂停注册的 API / CLI 路径。任务取消、`agent.close()` / `toolkit.close()` 以及 `toolkit.reset()` 提供对应停止与清理入口；它们不会撤销此前已经发生的桌面效果。

依据：[Agent 装配与循环入口](../computer_use_agent/agent.py)、[模型配置](../computer_use_agent/cli/config.py)、[Toolkit 与图文交付](../computer_use_agent/toolkit.py)、[历史](../computer_use_agent/history.py)、[反馈 Rail](../computer_use_agent/rails.py)、[结果提示](../computer_use_agent/outcome.py)、[模型传输重试](../computer_use_agent/resilience.py)、[路径路由](../computer_use_agent/routing/router.py)、[用户活动检测](../computer_use_agent/activity.py)。已有测试入口：[Agent](../tests/unit_tests/agent/test_agent.py)、[结果处理](../tests/unit_tests/agent/test_outcome.py)、[路由](../tests/unit_tests/agent/test_routing.py)、[模型重试](../tests/unit_tests/test_stream_retry.py)。

## 编译与经验复用（Compile / Experience）

这里的“编译”是将已经探索过的应用操作整理为**可验证、可发布、可再次调用的方法**，并非构建 Swift / C# / Rust 原生驱动。普通任务可以查找并使用已有方法；保存或修订方法由用户请求触发，不会自动将每次成功操作都发布成技能。

### CMP-01 编写与绑定应用方法

`Computer.document("compile")` 提供编写指引；`python -m computer_use.compile path APP` 获取可编辑的应用源码位置，首次可创建或从已发布版本初始化 `App` 子类。将业务流程写成带参数的同步方法，再用 `Computer.app(..., app_class=...)` 或 `Subclass.from_app(app)` 绑定到指定应用。

例如把“选中报表、选择导出格式、填写输出位置”的已验证步骤整理为 `export_report(format, output)`。这个方法名是业务示例，并非 SDK 内置接口。当前没有从任意屏幕录制自动生成可靠方法的完整产品流程，仍需显式编写和验证。

### CMP-02 验证、发布与回退

`python -m computer_use.compile verify` 执行一个候选示例，并调用独立的 `check(app, result, args)` 读取真实 UI 结果；有文件产物时可通过 `--output` 将文件字节交给检查函数。检查规则由调用方编写，不能只用候选方法声称“成功”作为验证。

`publish` 激活已验证的固定源码版本，`rollback` 切回旧的已发布版本。例如导出方法改了文件格式，要重新验证受影响方法，再发布那个确定版本。发布和回退修改经验版本选择，不会自动再次操作桌面。方法已返回但检查失败时可重查保留结果；有中断或可能已执行的动作，应先核对实际状态，不能盲目重跑。

### CMP-03 发现与复用已发布方法

`ExperienceLibrary.mentioned(query)` 查找本轮提到应用的已发布方法摘要；`library(app_id)` 解析可用的应用类。SDK 通过 `Computer(app_provider=library)` 或 `Subclass.from_app(app)` 使用它，MCP 默认接入经验 provider，并提供 `computer-use://experience/catalog{?text}` 资源。

例如下次再要求导出同类报表，可以调用已发布方法并传入新参数，减少重新探索。经验按系统与应用保存，不保证同一方法跨三端通用。经验加载失败时仍保留普通 App 路径；**已经运行的方法失败不会自动改走 GUI 重试或自动重编译**。方法正常返回也不保证本次业务结果正确，仍需检查目标状态。

### CMP-04 工作区程序准入与执行

除了 App 方法，仓库还提供一套**需要宿主显式集成**的多步程序库。`Artifact.read(...)` 读取 `manifest.json + program.py` 的程序合同，`Registry` 管理证据准入与撤销，`computer_use.programs.pipeline.execute(...)` 按步骤、期限与检查点执行，最后由宿主使用 `conclude(result, Check(...))` 独立验收。

例如宿主预先审核一个跨多个应用的程序，再调用固定版本执行。执行结束可以是 `awaiting_acceptance`，不能仅因程序返回就认定任务成功。这套库目前没有默认接入 Agent、MCP、Compile 或路径路由，也没有对应独立 CLI / MCP 工具；它不自动生成程序，更不应与 `ExperienceLibrary` 的方法发布混为一条链。

依据：[Compile 模块命令](../computer_use_engine/compile/__main__.py)、[方法验证](../computer_use_engine/compile/verification.py)、[版本发布](../computer_use_engine/compile/workspace.py)、[经验库](../computer_use_engine/compile/store.py)、[Skill 指引](../computer_use_engine/skills/compile-app/SKILL.md)、[程序执行](../computer_use_engine/programs/pipeline.py)、[程序准入](../computer_use_engine/programs/admission.py)、[独立验收](../computer_use_engine/programs/model.py)。已有测试入口：[经验可靠性](../tests/unit_tests/test_experience_reliability.py)、[方法源码](../tests/unit_tests/test_compile_source.py)、[程序准入](../tests/unit_tests/test_program_admission.py)、[程序运行](../tests/unit_tests/test_program_runtime.py)。

## 执行可视化（Execution visibility）

### SHOW-01 画中画（Preview）

画中画持续展示目标应用或窗口，方便用户观看 Agent 的执行过程。例如 Agent 在后台操作编辑器，用户通过预览看到目标画面的变化。macOS 还可合成同一应用的多个窗口；Windows 支持窗口预览；Linux 当前缺少原生连续帧源。

SDK 宿主可用 `computer_use_mcp.preview.window_preview(computer)` 取得 `PreviewStream`，通过 `local_url()`、`frames()` 或 `snapshot()` 消费画面；网页宿主可使用 `ComputerUsePreview.mount(...)` 播放器接入 MCP 或媒体预览源；独立浮窗/画中画的呈现还需要宿主或浏览器支持。预览是给用户看的持续画面，不等于模型自动收到新截图，也不代表具备录屏导出功能。

### SHOW-02 虚拟光标

虚拟光标把 Agent 的指针位置、点击或拖动状态显示出来，让用户看懂“刚才操作了哪里”。macOS / Windows 有原生展示实现，Linux 当前没有对应实现。

它随相应指针操作的执行链更新，**没有独立的公开 `show_cursor()` 或 `move_cursor()` SDK 方法**。维护时关联实际指针操作入口，不为树形展示杜撰接口。虚拟光标移动也不意味着系统真实鼠标一定移动。原生展示可通过 `COMPUTER_USE_POINTER=0` 关闭。

依据：[预览接入](../interface_adapter/mcp/preview/sdk.py)、[预览流](../interface_adapter/mcp/preview/stream.py)、[播放器](../interface_adapter/mcp/preview/player.js)、[Mac 虚拟光标](../os_adapter/macos/Sources/Preview/AgentPointer.swift)、[Windows 虚拟光标](../os_adapter/windows/Sources/Preview/AgentPointer.cs)。已有测试入口：[嵌入预览](../tests/unit_tests/test_embedded_window_preview.py)、[预览交付](../tests/unit_tests/test_preview_stream_delivery.py)。操作回执与执行日志不再作为本能力树节点；接口说明仍由[接口清单](backend-api-matrix.md)维护。

## 运行与接入（Runtime / Integration）

这一组按接入方式拆成四项。共享接入层可以在三端使用，实际能操作哪些桌面功能仍取决于前面的后端能力。

### RUN-01 SDK

Python 程序直接使用 `Computer`、`App`、`Element` 等对象，按“观察—定位—操作”组织任务。公开桌面方法同步返回，宿主负责模型推理与业务判断；SDK 本身不要求内置模型。

此处维护接入方式。应用方法的编写、验证、发布与复用已独立列为 CMP-01～03，工作区程序库另见 CMP-04，不再把这些用户能力埋在一个“SDK 接入”条目中。

### RUN-02 MCP

`computer-use-mcp` 启动服务，给已有 Agent 提供 `computer_use` 和 `computer_use_reset` 两个通用工具。`computer_use` 执行 SDK Python 代码，变量跨调用保留，所以前一轮找到的应用或创建的手势可以下一轮继续使用；`computer_use_reset` 重置执行环境。

点击、OCR 和持按拖动都通过同一通用工具调用，不分别增加一个同名 MCP 工具。已发布应用方法也能通过默认经验 provider 与 `computer-use://experience/catalog{?text}` 资源发现和复用，资源不算第三个工具。接入示例见 [MCP 指南](mcp.md)。

### RUN-03 DeepAgent

`computer_use_agent.create_agent()` / `ComputerUseAgent` 提供参考 Agent 装配，通过 `invoke()` 或 `stream()` 接收任务并运行。已有 DeepAgent 可以使用 `ComputerUseToolkit` 接入工具及提示；`computer-use-agent` 提供命令行入口。

例如宿主传入“把报表导出到指定位置”，Agent 负责观察、决定步骤和检查结果，SDK 执行具体操作。模型配置、工具循环与操作系统后端分工不同；接入 DeepAgent 不会补出后端未实现的 OCR 或独立桌面。用法见 [DeepAgent 指南](deepagent.md)。

### RUN-04 插件

这里把“插件”限定为**面向特定 Agent 宿主、可独立安装的 Computer Use 插件交付包**。当前基线没有相应 manifest、插件市场包或独立安装入口，因此单列此分类，但三端暂标 —，没有可列出的插件专用 API。

已有的是随 Python 包分发的 `compile-app` Skill：宿主可通过 `computer_use.skills.compile_skill_directory()` 找到目录，或读取 `Computer.document("compile")`。它指导应用方法编写与复用，归属 CMP-01～03 的现有能力；它不是一个安装后即可完整控制电脑的宿主插件。MCP 服务和 `@openjiuwen/computer-use-preview` 播放器也分别在 RUN-02、SHOW-01 维护，不重复算作插件成品。

依据：[SDK 声明](../computer_use_engine/__init__.pyi)、[经验库](../computer_use_engine/compile/store.py)、[Skill 包入口](../computer_use_engine/skills/__init__.py)、[打包配置](../pyproject.toml)、[MCP 服务](../interface_adapter/mcp/server.py)、[参考 Agent](../computer_use_agent/agent.py)、[Toolkit](../computer_use_agent/toolkit.py)。已有测试入口：[接口合同](../tests/regression/background/test_background_interface_parity.py)、[经验可靠性](../tests/unit_tests/test_experience_reliability.py)、[Agent](../tests/unit_tests/agent/test_agent.py)。

## 独立桌面（Isolated desktop）

### DESK-01 独立桌面会话（Windows child session）

**仅 Windows 支持。** 通过 `computer-use-mcp --desktop isolated`，让 SDK 和驱动在另一个交互会话里执行并提供预览。例如用户继续在主桌面工作，Agent 在独立桌面中操作应用，从而减少双方键鼠和画面的竞争。

`computer-use-isolated setup / enroll / status / clean` 提供配置、凭据登记、状态查询与清理；预览显示、尺寸等通过 MCP 的 `--isolated-*` 参数控制。系统条件和配置步骤见 [Windows 独立桌面指南](mcp.md#5-独立桌面模式windows)。这里隔开的是交互桌面，不等于文件、网络或凭据的安全沙箱。macOS 无对应入口；Linux 的 `computer-use-linux-session` 用于接入已有图形会话，不会创建这种独立桌面。

依据：[独立桌面实现](../interface_adapter/mcp/isolated.py)、[MCP 启动入口](../interface_adapter/mcp/server.py)。已有测试入口：[独立桌面合同](../tests/unit_tests/test_isolated_desktop.py)。

## 分类调整与后续维护

当前树为 8 大类、25 项二级能力：在原 6 大类、16 项基础上增加 5 项决策能力和 4 项编译/程序复用能力。下层能力组对应公开方法、参数、CLI 或明确标注的内部处理。能力表按用户可完成的主要用途评价；接口表则按那个具体方法的合同评价。迁移关系如下：

| 上一版条目 | 本版位置 |
| --- | --- |
| 原 APP-03 正常关闭与后台重开 | APP-03 窗口关闭与重新打开；后台 reopen 作为 macOS 专有扩展 |
| 原 RUN-01 中的经验复用 | CMP-01～03 独立维护；新增 CMP-04 宿主程序库 |
| 原 RUN-03 DeepAgent 只列接入 | 接入仍保留；实际模型、循环、反馈、路由、协作另列 DEC-01～05 |
| OBS-01 树查询 + OBS-02 文本/菜单/分页 | OBS-01 无障碍树查询与处理 |
| OBS-03 截图；OBS-04 OCR | OBS-02 截图；OBS-03 OCR |
| INPUT-01 点击/滚动 + DRAG-01～03 | INPUT-01 模拟鼠标，拖动与释放为其子能力 |
| INPUT-02 文本 + INPUT-03 按键/焦点 | INPUT-02 模拟键盘；原生动作继续使用 INPUT-04 |
| SHOW-03 回执与日志 | 从能力树删除；接口清单保留相关合同 |
| 原 RUN-01 综合接入 | 拆为 RUN-01 SDK、RUN-02 MCP、RUN-03 DeepAgent、RUN-04 插件；经验复用另见 CMP |
| 原 RUN-02 环境准备、RUN-03 会话恢复 | 从能力树删除；配置与接口文档继续维护 |
| 原 RUN-04 独立桌面 | 新增“独立桌面”大类，编号 DESK-01 |

- **能力树维护用途与覆盖范围。** 总表和树形层级同步更新；已有通用界面路径可完成任务时，不能仅因缺少专用方法就标不支持。共享 Agent / Compile、宿主专用库和三端原生能力分清；真实未实现的能力不能用勾掩盖。
- **接口清单维护调用合同。** 方法完整签名、参数、平台专有入口和源码/已有测试位置放在[接口清单](backend-api-matrix.md)。不把参数、内部 RPC 或自动展示行为编成新 SDK 方法。
- **新增下层能力应方便理解。** 例如把点击、滚动、拖动列为鼠标子能力即可，不再按内部事件或错误码分叉。没有必要细分的节点直接列接口。
- **证据与基线明确。** 固定一次源码 SHA；源码存在、自动测试和自然任务实机验收分别记录。本文测试链接是已有覆盖入口，不表示本轮全部运行。新增或移除接口时检查公开声明、运行时与 MCP 对齐；纯文档重组检查术语、接口映射、表格和链接。

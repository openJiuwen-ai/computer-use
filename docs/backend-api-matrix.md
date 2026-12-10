# CUA 公开接口三后端维护清单

基线：`develop` / `8b0f140249913adae8bac49695523b919d53ba11`，2026-12-11 固定。本文与[三后端能力树](backend-feature-tree.md)配套：能力树按产品能力阅读，本文按调用入口维护签名、参数、平台范围与证据。

**统一声明不等于三端已实现。** 以[公开类型声明][API]、[实际导出][EXPORTS]和调用到原生的路径共同核对。`native*` 能力与 RPC 仅作为实现证据，不另列为用户 API。本文描述源码支持范围，不代表三端真实桌面验收。已有测试链接用于定位覆盖；本次实际检查范围与结果见对应 PR 的验证说明，不能将所有链接视为本轮已通过的测试。

本基线已包含三端分段拖动与统一反馈、App 子类绑定、应用经验保存与复用，以及共享 Agent 的结果提示、历史预算和 CLI 模型传输恢复。全局持按与窗口定向持按使用同一组 DragGesture 方法，但输入范围、系统按钮状态和适用控件不同；Linux 两种持按仍限 X11。Agent 决策与经验复用属于共享层，复用的方法仍受执行电脑和应用能力限制。

## 先看哪些统一、哪些限定平台

| 类别 | 入口 | 维护位置 |
| --- | --- | --- |
| 三端共同定义的 SDK | `Computer`、`App`、`Element`、定位值、观察与回执类型；签名共享，实际可用路线需看平台列 | C / A / E / V / R 表 |
| 三端共享接入 | 基础 MCP 的 `computer_use` / `computer_use_reset`、参考 DeepAgent 装配 | MCP / AG 表 |
| 共同 SDK 中仅 macOS 有实现 | `Computer.list_windows`、`App.reopen` | C-07 / A-04 |
| 三端持按与反馈接口 | `Computer.begin_drag`、`App.begin_drag`、`DragGesture`；Linux 限 X11，按原生能力协商 | C-13 / A-13 / D 表 |
| 三端共享的经验保存与复用 | `Computer.document("compile")`、`ExperienceLibrary`、模块命令与经验目录资源；经验按系统/应用存放 | C-17 / X 表 / CLI-08 |
| 共同 SDK 中仅 Windows 支持的参数 | `Computer.app(window_title=...)` 精确标题绑定 | C-06 |
| 共同 SDK 中目前只覆盖 Mac/Win 的路线 | `App.close_window`、`Computer.paste`、原生 OCR/视觉句柄来源；三者各有独立限制 | A-03 / C-16 / A 的视觉参数表 / V 表 |
| macOS 专有宿主 helper | `prepare_window_sharing`，用于系统窗口选择器授权 | H-01 |
| Windows 专有运行入口 | `computer-use-mcp --desktop isolated`、`computer-use-isolated` 管理命令 | CLI-02 / CLI-03 |
| Linux 专有运行入口 | `computer-use-linux-session` 图形会话 launcher | CLI-06 |

“共同 SDK 中仅单端有实现”仍使用统一方法声明，不另造平台命名的 SDK。`VisualIndex.element`、`VisualElementInfo.center` 等纯 Python 值操作在三端共用；Linux 缺原生 OCR 数据来源不能推导这些值操作也不存在。

## 范围与标记

| 标记 | 含义 |
| --- | --- |
| 共享 | Python/接入层行为三端共用；其产生的对象后续仍受实际后端限制 |
| ✓ | 基本方法已有实现；权限、目标资格、支持的桌面环境和参数边界仍须满足，条件写在同一行 |
| △ | 所列核心范围只有部分可用；不因缺少单端扩展、需要授权或应用兼容条件就整体降级 |
| — | 当前无对应实现，或公共层明确拒绝；不把同名声明/测试替身视为支持 |

Linux 的图像和模拟输入按已实现的 **X11 范围标 ✓**，并逐行保留条件；不表示 Wayland 已实现同等能力。X11 取像依赖相应截图能力。全局合成键鼠及既有一次性指针路线需要 XTEST；App 窗口定向持按使用 XSendEvent，不要求 XTEST，焦点准备也可不依赖 XTEST。窗口后台截图要求 mapped 窗口和 Composite ≥0.2，桌面根窗口截图不依赖 Composite。Wayland 的 AT-SPI 读取、动作和合格文本编辑，不等于完整桌面输入。macOS App/Element 不自动升级全局事件；Windows/Linux 的合格路线可能激活窗口并使用全局输入。`allow_global_input=False` 只限制依赖全局输入的路线，不代替系统权限，也不关闭独立合格的无障碍动作。

```text
公开接口
├─ Computer：会话、目录、App 绑定、桌面观察、全局输入
│  └─ DragGesture：全局/窗口定向持按、移动、观察、状态、释放
├─ App：子类复用、窗口范围、观察、定位、对象输入与窗口持按
├─ Element / Target：无障碍对象与不可变定位值
├─ VisualElement / VisualIndex：同帧 OCR 视觉引用
├─ 观察与执行结果：Observation、ActionResult、TextPage、错误与影响
├─ 宿主程序子模块：Artifact、Registry、execute、ProgramContext、Check/conclude
└─ 接入入口：MCP 两工具、应用经验库、宿主预览/平台 helper、DeepAgent、CLI
```

核心 SDK 按[类型声明][API]去重 `Computer.app` 的 overload 后，共 **51 个显式方法（含静态文档方法、构造与上下文协议）+ 7 个只读属性**；另记录选项/返回类型、运行时显式拒绝方法和接入入口。另按根包实际 `__all__` 复核 **34 个导出名称**，均在操作对象、选项/别名、视觉类型、目录/观察/回执、错误与版本各节覆盖；计数用于检查遗漏，不用于比较后端能力多少。

本版保留原 95 个接口维护 ID，新增 P-01～P-05 五个宿主程序条目，共 **100 个维护条目**。能力映射中的 25 个业务节点不计入这个接口条目数；P 表使用子模块入口，也不增加根包的 34 个导出名称。

## 与 25 项能力节点对应

下表仅将[能力树](backend-feature-tree.md)映射到真实入口，不另计接口数量。具体签名与平台范围继续以各维护表为准；构建、授权、会话和故障恢复仍在本文维护，不再作为新的业务能力节点。

| 能力 ID | 主要入口 | 本文维护位置 |
| --- | --- | --- |
| APP-01 应用发现与启动 | `Computer.list_apps()`、`Computer.app(selector)`；首次显式 `App.read()` 解析实例并按需启动，没有独立公开 `App.launch()` | C-04 / C-05 / A-05 |
| APP-02 窗口目录选择 | `App.read(window=...)` 及 App 输入/定位的 `window=`；Mac `Computer.list_windows(app_name=...)`、Win `Computer.app(window_title=...)` 为扩展入口 | C-06 / C-07 / A 表 |
| APP-03 窗口关闭与重新打开 | 三端可使用鼠标、键盘或原生动作完成应用提供的 GUI 流程；另有 `App.close_window(window)`〔Mac/Win〕、`App.reopen()`〔Mac〕辅助入口，方法缺失仍逐项标明 | A-03 / A-04 / E-04 / E-08 / E-10 / E-11 |
| OBS-01 无障碍树查询与处理 | `App.read(view='tree', menu_path=...)`、`App.element(...)`、`Element.read(cursor=...)` / `read_text(...)`、`Observation.read_details(...)` | A-05 / A-06 / E-02 / E-03 / R-01 |
| OBS-02 截图与坐标映射 | `Computer.read(view='image')` / `App.read(view='image')`（也可用 `view='both'`）、`Computer.point(...)` / `App.point(...)` | C-08 / C-09 / A-02 / A-05 |
| OBS-03 OCR 与视觉引用 | `App.read(view='both', visual='always')`；`view='both', visual='auto'` 时按树内容决定是否识别，`App.element(VisualRef(n))` 取得视觉句柄 | A 的视觉参数表 / V 表 |
| INPUT-01 模拟鼠标 | Computer / App / Element 的 `click` / `scroll`；Computer / App 的 `drag` / `begin_drag`；`DragGesture.move_to` / `move_and_observe` / `status` / `release` | C-10～13 / A-07～09 / A-13 / E-04～05 / D 表 |
| INPUT-02 模拟键盘 | Computer / App / Element 的 `type_text` / `paste` / `press_key`；`Element.focus()`，替换用 `Element.type_text(replace=True)` | C-14～16 / A-10～12 / E-06～09 |
| INPUT-04 元素原生动作 | `Element.perform_action(action)`、`Element.open_menu()`；可调用的动作由当前无障碍对象提供 | E-10 / E-11 |
| DEC-01 决策与执行循环 | `ComputerUseAgent.invoke(...)` / `stream(...)`；继承 DeepAgent 循环，本仓装配桌面工具、提示与 Rail，`AgentConfig.max_iterations` 限定迭代 | AG-01 / AG-02；下节来源边界 |
| DEC-02 模型交互与上下文 | openJiuwen `Model` 配置、工具多模态结果交付、`conversation_id`、`agent.compact()`；CLI 模型配置与流恢复 | AG-01～05 / CLI-07；下节模型、历史与恢复说明 |
| DEC-03 结果核对与反馈调整 | `toolkit.call(...)` 返回回执/图像，结果标注与 Rail 提示引导重新观察、调整步骤；业务结果仍由模型/调用方核对 | AG-05；[结果标注](../computer_use_agent/outcome.py)、[Rail](../computer_use_agent/rails.py) |
| DEC-04 多路径选择（GUI/API/CLI/SDK） | `toolkit.route_task(inputs)`；注册路径可用 API、CLI 或 SDK 代码模板执行，GUI fallback 交回普通电脑工具；SDK 模板不是第四个 `PathKind` 枚举 | AG-06 / AG-07；[执行器](../computer_use_agent/routing/executors.py) |
| DEC-05 用户介入与任务停止 | `AgentConfig(pause_on_user_input=True)`、取消调用任务、`agent.close()` / `toolkit.close()` / `toolkit.reset()`；活动探针 Linux 限 X11，停止不回滚已执行效果 | AG-03 / AG-05 / AG-07 / CLI-07 |
| CMP-01 编写与绑定应用方法 | `Computer.document("compile")`、App 子类、`Computer.app(..., app_class=...)` / `Subclass.from_app(app)`；模块命令 `path` 定位编辑源码 | C-05 / C-17 / A-01 / CLI-08 |
| CMP-02 验证、发布与回退 | `python -m computer_use.compile verify/publish/rollback`；`check(app, result, args)` 或文件结果检查，发布已验证的固定源码版本 | CLI-08 / X-07；[验证](../computer_use_engine/compile/verification.py)、[发布](../computer_use_engine/compile/workspace.py) |
| CMP-03 发现与复用已发布方法 | `ExperienceLibrary`、`library.mentioned(query)`、`Computer(app_provider=library)`；MCP 经验目录资源与调用记录 | X-01～06 / C-01 / C-05 |
| CMP-04 工作区程序准入与执行 | `computer_use.programs` 子模块的 `Artifact`、`Registry`、`execute`、`ProgramContext`、`Check/conclude`；需宿主显式集成，默认 Agent/MCP/Compile 未接入 | P 表；下节程序与经验库边界 |
| SHOW-01 画中画 | `computer_use_mcp.preview.window_preview(computer)`、`PreviewStream.local_url/frames/snapshot/close`；前端 `ComputerUsePreview.mount(...)`，画中画由播放器请求宿主/浏览器支持 | H-02～04；[预览指南](mcp.md#在-mcp-apps-宿主中显示窗口预览) |
| SHOW-02 虚拟光标 | Mac / Win 原生输入时自动展示；驱动环境 `COMPUTER_USE_POINTER=0` 可关闭。无独立 `Computer.show_pointer()` 方法；Windows MCP 横幅另用 `--agent-display-name` 配置名称 | [Mac 指针](../os_adapter/macos/Sources/Preview/AgentPointer.swift)、[Win 指针](../os_adapter/windows/Sources/Preview/AgentPointer.cs) / CLI-01 |
| RUN-01 SDK | `Computer` / `App` / `Element` 及返回类型；应用方法编写、发布与复用见 CMP 节点 | C / A / E / D / V / R / X 表 |
| RUN-02 MCP | `computer-use-mcp`；模型工具 `computer_use`、`computer_use_reset` | MCP 表 / CLI-01 |
| RUN-03 DeepAgent | `create_agent` / `ComputerUseAgent`、`ComputerUseToolkit`、`computer-use-agent` | AG 表 / CLI-07 |
| RUN-04 插件 | 当前未独立交付，无插件 API；已有包内 `compile-app` Skill、经验库与 MCP 接入，不视为独立插件成品 | C-17 / X 表 / CLI-08；[包内 Skill](../computer_use_engine/skills/compile-app/SKILL.md) |
| DESK-01 独立桌面会话 | Windows `computer-use-mcp --desktop isolated`、`computer-use-isolated setup/enroll/status/clean` | CLI-02 / CLI-03 |

## 共享 Agent 与应用方法行为的来源边界

这些行为在 Python Agent/Compile 层维护，不是 Mac、Windows、Linux 各自实现一套决策器。`decisions` 指观察后作决定、调用工具、利用反馈继续任务的循环；当前没有独立公开的 `Decisions` 类、工具或模型端点。`ComputerUseAgent` 继承 openJiuwen `DeepAgent`，本仓的 `ComputerUseToolkit` 与 `ComputerUseRail` 把桌面操作接进上游循环。上游依赖是 `openjiuwen>=0.1.19.post3`；直接使用 SDK/MCP 时，也可由其他宿主承担决策循环。[装配](../computer_use_agent/agent.py)、[依赖](../pyproject.toml)、[接入指南](deepagent.md)

| 行为组 | 真实入口、实现与边界 |
| --- | --- |
| 任务循环与续接 | `agent.invoke({"query": ..., "conversation_id": ...})` / `agent.stream(...)` 调用上游循环，本仓包裹一次活动范围并在结束时清理；`max_iterations` 限定迭代，桌面工具串行派发。流式输出不是业务成功证明。[Agent](../computer_use_agent/agent.py)、[活动范围](../computer_use_agent/connection.py) |
| 模型配置与多模态交付 | 调用方提供 openJiuwen `Model`，以 `ModelClientConfig` / `ModelRequestConfig` 配置服务与请求；模型须支持所需工具调用/图片输入。`toolkit.call` 转换 MCP 文字、图像和图片标签，保留 `observation_scope`、动作后取像标注与执行进度，交给框架送入模型。[模型示例](deepagent.md#3-创建电脑操作-agent)、[工具转换](../computer_use_agent/toolkit.py) |
| 历史整理与上下文压缩 | 本仓在模型调用前折叠重复完整树、按范围复用相同截图，并保留最近 8 张工具截图（用户原始参考图不计入）。工具文字以 150000 字符为预算、优先保留最新结果，旧结果保留开头；最新完整结果等仍可能使总量超过预算，这不是硬 token 上限。`agent.compact()` 使用上游 `DialogueCompressor`，不会重置持久 Python 会话。[历史处理](../computer_use_agent/history.py)、[Rail](../computer_use_agent/rails.py)、[压缩装配](../computer_use_agent/agent.py) |
| 模型传输恢复 | CLI `config.build` 将 `model_timeout` 等映射到原生客户端，并安装 `install_stream_retry`：默认最多 3 次，仅在首个 chunk 前遇到指定传输故障时重试；已有输出、读超时和 HTTP 状态错误不由此包装重试。`model_stream_retries=1` 可关闭；直接 `create_agent(model)` 不会自动安装该包装。[CLI 配置](../computer_use_agent/cli/config.py)、[重试实现](../computer_use_agent/resilience.py) |
| 结果核对与反馈调整 | `outcome.annotate_result` 区分已派发但未确认、未发出输入、接收窗口不明等结果；Rail 对重复无效果失败、同范围动作后相同图片增加提示。提示促使模型观察和改变步骤，不是自动业务验收、硬性防重复或输入重放。相同像素也不证明其他窗口或业务数据没有变化。[结果标注](../computer_use_agent/outcome.py)、[Rail](../computer_use_agent/rails.py) |
| 注册路径选择 | `route_task` 使用注册表、资格、历史统计及评分选择路径，支持子任务与显式 `choose`。`PathKind` 仅 `api/cli/gui`；SDK 是 `SdkSpec.code_template` 的执行形式，经普通 `computer_use` 执行。GUI fallback 尚未执行 GUI 任务，`routing_status=completed` 也不等于业务成功。[路由](../computer_use_agent/routing/router.py)、[路径类型](../computer_use_agent/routing/paths.py)、[执行器](../computer_use_agent/routing/executors.py) |
| 用户介入、取消与停止 | `pause_on_user_input` 默认关闭；启用后只在派发边界等待活动结束，再将“先重新观察”的提示交给模型，旧代码不派发。探针 Mac/Win 可用，Linux 需要 X11/libXss，Wayland 无同等探针。取消可能发生于输入已发送之后；`close/reset` 清理连接/执行环境，不回滚界面或文件。[暂停](../computer_use_agent/activity.py)、[工具关闭](../computer_use_agent/toolkit.py)、[取消与重置](../computer_use_agent/connection.py) |
| 应用方法编写、验证与复用 | Compile 框架由本仓实现，详细入口见 X 表与 CLI-08。App 子类绑定、固定版本验证/发布/回退、目录发现与复用分开；`verify` 可真实执行候选方法，`publish` 不重新执行业务，正常返回也不保证未来每次调用成功。当前没有独立可安装宿主插件，也没有自动录制人类 GUI 示教入口。[Compile](../computer_use_engine/compile)、[操作指引](../computer_use_engine/skills/compile-app/SKILL.md) |
| 工作区程序准入与执行 | `computer_use.programs` 是本仓另一组宿主辅助合同，不是 ExperienceLibrary：宿主提供程序产物、准入记录、执行事件及独立验收，按宿主审定的程序版本与合同执行。默认 Agent、MCP、Compile 与 `PathRegistry` 未自动接入，没有专用 MCP/CLI 入口，不自动生成、挑选或修复业务程序。详见 P 表。[程序合同](../computer_use_engine/programs)、[准入](../computer_use_engine/programs/admission.py)、[执行](../computer_use_engine/programs/pipeline.py) |

本基线还保留调用范围内的恢复和预算控制，不能把它们理解为另一套模型决策 API：Mac 显式 `read(view='both')` 在特定图像失败时可交付先前已收集的文字，但不恢复已失效的元素/图像引用；Mac 同一次多窗观察共享取像预算，窗口截图/预览使用本机采集服务。`COMPUTER_USE_EXEC_TIMEOUT_MS`、`COMPUTER_USE_POSTWRITE_OBSERVATION_MS`、`COMPUTER_USE_LATENCY_TARGET_MS`、`COMPUTER_USE_MIN_CALL_MS` 及 Windows 的 `COMPUTER_USE_WORKER_START_TIMEOUT` 是宿主调节预算的环境设置，不新增 SDK 方法，也不改变已派发动作的事实。[读后备](../computer_use_engine/interaction/read/views/publication.py)、[取像预算](../computer_use_engine/interaction/read/acquisition/images/capture.py)、[Mac 采集服务](../os_adapter/macos/Sources/Capture/Service)、[MCP 执行](../interface_adapter/mcp/session.py)、[原生生命周期](../computer_use_engine/native/lifecycle.py)

## 公共参数合同

下表适用于后续各行；不是新增入口。

| 参数/类型 | 实际合同与平台边界 | 实现 / 已有测试入口 |
| --- | --- | --- |
| `Point = tuple[float, float]` | `Computer` 直接屏幕点须为两个有限数，可为负；macOS 单位为屏幕 point。`Computer.point` / `App.point` / App 原始坐标取自最近交付图片，使用非负图片像素，左上为原点；SDK 换算缩放与偏移。任意裁剪 PNG 不自动获得映射 | [参数校验][PARAM]、[Target][TARGET]；[全局基础合同][T-GLOBAL]、[图像坐标交付][T-IMAGE] |
| `Target` | 不可变定位值，由 `Element.target`、`Computer.point` 或 `App.point` 取得；无公开构造/操作方法。保留原连接、窗口、节点或图像绑定；输入通道由调用方法决定 | [类型][API]、[实现][TARGET]；[App/Window 范围][T-WINDOW] |
| `ClickOption(button='left', count=1)` | `button` 为 left/right/middle，`count` 为 1/2；传 `None` 使用默认。参数合法不保证某控件有可用右键/双击路线 | [参数][PARAM]、[值类型][TYPES]；[接口一致性][T-PARITY] |
| `Direction` / `pages` | up/down/left/right；`pages` 为有限正数，默认 1。滚轮量、ScrollPattern/AT-SPI 动作范围按后端与目标解释，不承诺固定像素 | [参数][PARAM]、[滚动解析](../computer_use_engine/interaction/write/resolution/scroll.py)；[滚动资格](../tests/regression/test_text_qualification_boundaries.py) |
| `text` / `replace` | `type_text` 接受合法 Unicode 单行文字；换行、制表符用 `paste`，控制键用 `press_key`。`replace=True` 仅 Element 表达全文替换。后端仍有编码/大小/控件资格限制 | [文本校验][VALID]；[文本资格][T-TEXT]、[Linux 编码][T-LINUX-TEXT] |
| `key` | 命名键/字母数字/受支持标点，修饰符 super/ctrl/alt/shift 用 `+` 连接；macOS 接受 cmd 别名。按键属于接收者输入，不等同文本插入 | [键校验][VALID]；[全局文本](../tests/regression/background/test_global_text_dispatch.py) |
| `window` / 数字 ref | 使用当前会话返回的整数编号；`window=` 限定本次 App 调用，不改绑既有 Element/Target。名称/路径可刷新解析，数字 ref 保留原身份；不自行猜编号 | [App scope][SCOPE]、[句柄][CLIENT]；[App/Window 范围][T-WINDOW] |
| `cursor` / `length` | cursor 为对应观察/文本返回的不透明续页值；不可跨对象/范围移用。文本长度默认 4096，合法 1–16384 个 Python 字符 | [参数][PARAM]、[观察](../computer_use_engine/session/observation.py)；[文本 cursor][T-CURSOR] |

## Computer：会话、发现、绑定与桌面操作

下表中的方法名均为 `computer_use.Computer`。除明确标注外，返回同步结果；异步通信由内部执行器承担，嵌入异步/GUI 宿主时应在工作线程调用阻塞方法。

| ID / 调用 | macOS | Windows | Linux | 重要参数、结果与边界 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| C-01 `Computer(*, allow_global_input=True, app_provider=None)` | 共享 | 共享 | 共享 | `allow_global_input` 必须为 bool，且受宿主许可上限约束；`app_provider: Callable[[str], type[App] \| None]` 只选 Python App 子类，不授予新原生能力 | [构造][CLIENT]、[宿主策略](../computer_use_engine/client/host.py)；[公开合同][T-PUBLIC]、[执行器][T-EXEC] |
| C-02 `close()` | 共享 | 共享 | 共享 | 关闭本 Computer 及持有资源，清理手势/连接；不保证撤销已执行的输入效果 | [执行器][EXEC]；[宿主退出](../tests/unit_tests/test_host_shutdown.py)、[持按取消][T-HELD-CANCEL] |
| C-03 `__enter__()` / `__exit__(exc_type, exc_value, traceback)` | 共享 | 共享 | 共享 | `with Computer() as computer:`；退出调用 close；不是桌面事务回滚 | [Computer][CLIENT]；[执行会话][T-EXEC] |
| C-04 `list_apps()` | ✓ 安装目录与运行实例 | ✓ 运行窗口应用目录 | ✓ AT-SPI/X11 运行应用及 Gio 桌面项 | 返回 `list[AppInfo]`，可含可见窗口数量和最多两个短标题摘要；摘要不分配窗口 ref，缺失不表示零窗口。Windows 的按 selector 查询安装启动项属于 C-05/A-05 的另一条路径，不能以此推断无应用启动能力 | [目录][DIRECTORY]、[发现](../computer_use_engine/interaction/query/instances/pipeline.py)；[Win 目录](../tests/regression/test_windows_application_directory.py)、[别名](../tests/regression/test_compat_application_alias_lookup.py) |
| C-05 `app(selector, *, app_class=None)` | 共享绑定 | 共享绑定 | 共享绑定 | selector 为应用数字 ref 或字符串；显式 `app_class` 优先，否则 provider 对字符串 selector 或目录的非空 identifier 选类；返回指定子类，缓存按 selector/ref 与类区分。获取句柄不等于已启动；显式 `read` 可按需启动 | [绑定][CLIENT]、[目录身份](../computer_use_engine/interaction/agent/pipeline.py)；[签名/表面合同][T-PARITY] |
| C-06 `app(*, window_title, app_class=None)` | — | ✓ | — | 完整原生标题精确匹配且须唯一；与 selector 互斥，最多 4094 UTF-16 单元。此分支不调用 `app_provider`，可显式传子类；后续保持严格窗口范围 | [绑定][CLIENT]、[传输](../computer_use_engine/native/transport.py)、[Win Read][W-READ]；[标题范围](../tests/regression/background/test_windows_window_title_scope.py)、[窗口合同][T-WINDOW] |
| C-07 `list_windows(*, app_name)` | ✓ | — | — | 准确应用显示名；返回 `WindowCatalogue` 的 app_id/window_ref/title/app_is_foreground 与 stop_reasons；窗口元数据不是完整无障碍目录 | [目录门槛](../computer_use_engine/interaction/read/acquisition/directory/pipeline.py)；[窗口目录](../tests/regression/test_compat_window_catalogue.py) |
| C-08 `read(*, view='both', full=False)` | ✓ 桌面图需取像授权 | ✓ | ✓ X11；Wayland 无桌面图 | 返回 `Observation`；桌面文字是目录/窗口与显示器元数据，不是所有应用树的拼接。此处按 stub 列签名；本基线运行时另接受 `visual='never'/'auto'/'always'` 兼容参数，但桌面不做 OCR，三值效果相同，stub 尚未声明该参数 | [Computer.read][CLIENT]、[桌面读](../computer_use_engine/interaction/read/acquisition/images/desktop)；[桌面合同](../tests/regression/compatibility/test_desktop_read_execution.py) |
| C-09 `point(at)` | 共享；依桌面图 | 同左 | ✓ 需 X11 图像 | 将最近交付桌面图像的像素保留为 Target；不执行输入，也不强制重新截图 | [Computer][CLIENT]、[Target][TARGET]；[坐标交付][T-IMAGE] |
| C-10 `click(options=None, *, at=None, target=None)` | ✓ CGEvent；窗口目标可置前 | ✓ SendInput；窗口目标保留绑定 | ✓ X11/XTEST | at/target 恰选一个。屏幕点/桌面图点直接全局；Mac/Win 应用图点或 Element 可按原窗口准备并重查。Linux 无同等窗口前台点击合同 | [全局分流][GLOBAL]、[Mac Driver][M-DRIVER]、[Win 写][W-WRITE]、[Linux 全局][L-GLOBAL]；[Mac 窗口点击](../tests/unit_tests/test_global_window_click.py)、[Win 点击](../tests/unit_tests/test_windows_foreground_click.py) |
| C-11 `scroll(direction, *, at=None, target=None, pages=1)` | ✓ | ✓ | ✓ X11/XTEST | at/target 恰选一个；有绑定的目标先定位为屏幕点，不承诺与 click 相同的置前准备；属于全局输入 | [全局分流][GLOBAL]、三端写入同 C-10；[全局基础][T-GLOBAL] |
| C-12 `drag(start, end)` | ✓ | ✓ | ✓ X11/XTEST | Point/Element/Target；完整一次性按下、移动、释放，端点须不同；图像/元素目标转屏幕位置。不等同窗口后台拖动 | [全局分流][GLOBAL]、三端写入同 C-10；[基础合同][T-GLOBAL] |
| C-13 `begin_drag(start, *, timeout=30)` | ✓ 全局鼠标事件 | ✓ SendInput，固定输入线程 | ✓ X11/XTEST，独立输入进程 | 返回 DragGesture；全局左键持按；timeout 为有限 1–60 秒绝对期限，从原生按下起算，读取/模型响应计入且移动不续期；不自动置前 | [公共调用][CLIENT]、[全局分流][GLOBAL]、[Win 持按][W-DRAG]、[X11 持按][L-DRAG]；[持按合同][T-HELD]、[SDK持按范围合同][T-APP-DRAG] |
| C-14 `type_text(text)` | ✓ | ✓ | ✓ X11/XTEST，当前 XKB 可表示字符 | 全局当前系统接收者；不自动选元素/focus/replace；不强制写后读取 | [全局分流][GLOBAL]、[Win 当前接收者](../os_adapter/windows/Sources/Control/NativeDesktopKeyboard.cs)、[Linux 全局][L-GLOBAL]；[全局文本](../tests/regression/background/test_global_text_dispatch.py) |
| C-15 `press_key(key)` | ✓ | ✓ | ✓ X11/XTEST | 全局当前键盘接收者；遵守宿主许可与原生配对清理，不承诺业务效果 | 实现与测试同 C-14；[键校验][VALID] |
| C-16 `paste(text)` | ✓ | ✓ | — | Mac 临时剪贴板/条件恢复；Windows 发布内容并 Ctrl+V，新内容留在剪贴板；Linux 改用合格 App/Element.paste。派发不是粘贴完成确认 | [全局分流][GLOBAL]、[Mac 剪贴板][M-PASTE]、[Win paste][W-PASTE]；[原生机制测试](../tests/regression/background/test_windows_intent_mechanisms.py)、[授权](../tests/regression/mcp/test_input_authorization.py) |
| C-17 `Computer.document("compile")`（staticmethod） | 共享 | 共享 | 共享 | 返回包内经验保存/复用指南 Markdown；当前仅 compile 主题，不启动桌面、不自动保存经验 | [静态方法][CLIENT]、[打包指南](../computer_use_engine/skills/compile-app/SKILL.md)；[同一指南验证](../tests/unit_tests/test_compile_files.py) |

### App 子类绑定的维护边界

`Computer.app(..., app_class=MyApp)` 和 `Computer(app_provider=provider)` 创建的类须继承 App，并兼容基类内部绑定构造参数。provider 收到的是字符串 selector 或目录 identifier，identifier 缺失时不会为数字 ref 猜应用名；`window_title` 分支须显式选类。子类仅承载用户自定义的应用方法，三端底层能力不随类变化。

`MyApp.from_app(app)` 见 A-01：沿用同一活 App，不重新发现、启动或创建原生连接。该分支用 `object.__new__` 创建子类视图，不调用子类 `__init__`；已有对应类型时直接返回原对象。基类公开操作转发给原句柄，保持其窗口、观察和定位上下文。不能据此推断自定义子类方法已具备平台无关性。

相关覆盖除[签名/导出表面][T-PARITY]与[公开合同][T-PUBLIC]，现在还包括[经验复用的同句柄验证](../tests/unit_tests/test_experience_reliability.py)和[App 手势子类视图复用](../tests/regression/test_app_held_drag.py)。这些验证真实的共享执行路径，仍不替代应用经验在三端目标应用中的实际效果验收。

## App：应用视图、观察、定位与输入

App 没有普通用户可直接调用的 `App()` 构造路线；使用 Computer.app 或 App.from_app。下表均为同步方法。共享 `window=` 规则见公共参数合同。

| ID / 调用 | macOS | Windows | Linux | 重要参数、结果与边界 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| A-01 `App.from_app(app)`（classmethod） | 共享 | 共享 | 共享 | 返回当前类视图并复用原句柄；详见上节，不是新 App 实例/连接的重新绑定 | [App / 转发装饰器][CLIENT]；[表面合同][T-PARITY]、[复用行为](../tests/unit_tests/test_experience_reliability.py) |
| A-02 `point(at, *, window=None)` | 共享 | 共享 | ✓ 图像需 X11 | 返回当前 App/指定窗口最近交付图像上的 Target，保留成员窗口、缩放与图像身份，不执行输入 | [App][CLIENT]、[Target][TARGET]；[App 窗口范围][T-WINDOW] |
| A-03 `close_window(window)` | ✓ 原窗口 close 控件与有界恢复 | ✓ UIA Window.Close，须 WindowPattern | — | 正常请求关闭指定窗口，保留保存确认/后继窗口观察；不自动保存、丢弃或关闭其他窗口；返回 ActionResult | [关闭解析](../computer_use_engine/interaction/write/request/passes/resolve_window_close.py)；[关窗](../tests/regression/test_close_window.py)、[绑定](../tests/regression/background/test_window_close_binding.py) |
| A-04 `reopen()` | ✓ 运行应用后台请求重新开窗 | — | — | 仅应用范围，精确标题 App 不允许；已存在窗口可无操作；回执不保证一定新建窗口 | [reopen](../computer_use_engine/interaction/application_reopen.py)；[观察合同](../tests/regression/background/test_macos_reopen_observation.py) |
| A-05 `read(*, view='tree', full=False, menu_path=None, allow_foreground=False, window=None, visual='never')` | ✓ AX/SCK/OCR | ✓ UIA/WGC/OCR | ✓ AT-SPI；image/both 需 X11 | 返回 Observation；默认 tree。显式读可按需启动并绑定应用；普通读不等于自动选择前台。菜单、OCR及准备参数另见下表 | [App.read][CLIENT]、[读管线][READ]、[三端读][M-READ] / [W-READ] / [L-READ]；[启动合同](../tests/regression/compatibility/test_application_launch_contract.py)、[视觉读][T-VISUAL-READ] |
| A-06 `element(target, *, timeout_ms=3000, window=None, fresh=False)` | ✓ AX/视觉 | ✓ UIA/视觉 | ✓ AT-SPI | 数字 ref、名称、ElementPath 或 VisualRef；timeout_ms 为整数 0–10000；fresh 只使名称/路径现场查询，不改绑数字 ref；可返回 Element 或有同帧 OCR 证据的 VisualElement | [App.element][CLIENT]、[定位](../computer_use_engine/interaction/query)；[窗口范围][T-WINDOW]、[视觉索引][T-VISUAL] |
| A-07 `click(options=None, *, at, window=None, force_pointer=False)` | ✓ 定向事件/可等价菜单 Press | ✓ SendInput 与原窗口准备 | ✓ X11/XTEST | at 为图片像素或 Target。force_pointer=True 要求图像点并排除等价菜单/对象动作；不表示允许全局事件。Windows 需要相应输入授权 | [App][CLIENT]、[UI 图像管线][UI]、三端控制；[命中](../tests/regression/background/test_linux_click_hit_geometry.py)、[点击优先级](../tests/unit_tests/test_windows_foreground_click.py) |
| A-08 `scroll(direction, *, at, pages=1, window=None)` | ✓ 定向滚轮 | ✓ 物理滚轮 | ✓ X11/XTEST | 图片/Target 映射到原窗口；不同于 Element.scroll 的语义容器路线，仍应检查实际滚动 | [App][CLIENT]、[UI][UI]；[App/Window 范围][T-WINDOW] |
| A-09 `drag(start, end, *, window=None)` | ✓ 定向一次性拖动 | ✓ SendInput | ✓ X11/XTEST | 图片点或 Target；一般同一捕获成员窗口。macOS 另可用元素绑定 Target 端点；Windows/Linux 的此一次性入口仍不支持元素绑定端点。与 A-13 分段持按分别选路，派发不证明控件接受拖放 | [App][CLIENT]、[端点判定][UI]；[App 拖动](../tests/regression/background/test_app_drag_points.py)、[Linux 映射](../tests/regression/test_linux_capture_pointer_translation.py) |
| A-10 `type_text(text, *, window=None)` | ✓ 原窗口接收链/定向输入 | ✓ 定向消息或授权 SendInput | ✓ AT-SPI 合格编辑或 X11 键入 | 省略 window 沿最近明确交付的输入上下文；指定 window 固定接收窗口。SDK准备接收者，不因执行瞬间其他窗口抢焦点就改投目标 | [App][CLIENT]、[当前接收者](../computer_use_engine/interaction/write/resolution/current_receiver.py)；[文本接收者](../tests/regression/test_keyboard_text_receiver.py)、[窗口上下文][T-WINDOW] |
| A-11 `paste(text, *, window=None)` | ✓ 临时剪贴板，条件恢复 | ✓ Ctrl+V，新内容留存 | ✓ X11，XFixes/SAVE_TARGETS 等条件 | 目标窗口输入路线；须相应全局许可。Linux 限 64KiB、XFixes ≥2；仅旧内容存在时依赖 SAVE_TARGETS manager 与可保存格式，条件恢复不覆盖用户后来复制的新内容；Wayland 无通用粘贴路线 | [App][CLIENT]、[Mac][M-PASTE] / [Win][W-PASTE] / [Linux][L-PASTE]；[Linux输入合同](../tests/regression/background/test_linux_intent_contracts.py)（非剪贴板管理器实机验收）、[Win parser](../tests/regression/test_windows_paste_probe_parser.py) |
| A-12 `press_key(key, *, window=None)` | ✓ 定向键盘 | ✓ UIA 接收者准备+SendInput | ✓ X11/XTEST | 原窗口/元素接收链与恢复；不会转发给碰巧获得焦点的其他目标 | [App][CLIENT]、[写路由][WRITE]；[接收者准备](../tests/unit_tests/test_original_keyboard_preparation.py)、[Linux 接收者](../tests/regression/background/test_linux_focused_receiver.py) |
| A-13 `begin_drag(start, *, window=None, timeout=30)` | ✓ 原进程窗口定向事件 | ✓ 原 HWND/子接收者鼠标消息 | ✓ X11 XSendEvent；不要求 XTEST | 返回同一个 DragGesture 类型；start 可为图片点/Element/Target，固定创建时的原 App 与窗口，后续不能跨窗。timeout 同 C-13；不移系统鼠标、不改全局按钮状态、不自动全局降级；控件必须接受相应定向事件 | [App 入口][CLIENT]、[范围绑定][APP-DRAG]、[Win定向][W-APP-DRAG]、[X11定向][L-APP-DRAG]；[SDK范围与反馈][T-APP-DRAG]、[三端说明](app-drag.md) |

### App.read 与 App.element 参数的差异

| 参数/形式 | macOS | Windows | Linux | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- |
| `view` / `full` | tree/image/both；取像需对应授权 | tree/image/both；隐藏/最小化窗口取像受限 | tree 可走 AT-SPI；图像需 X11 | [读管线][READ]；[读预算](../tests/unit_tests/test_read_projection_budget.py)、[diff 交付](../tests/regression/compatibility/test_mcp_default_diff_delivery.py) |
| `menu_path=['标题', ...]` | 专用应用/窗口菜单发现与精确路径 | 只能遍历 UIA 已公开菜单源 | 只能遍历 AT-SPI 已公开菜单源 | 1–8 个非空标题、每项不超过 256 UTF-16 单元，必须 view='tree'；精确 window_title App 禁止。共享路径解析不保证隐藏菜单可读。[菜单管线](../computer_use_engine/interaction/read/acquisition/menus)；[菜单发现](../tests/regression/test_window_menu_discovery.py) |
| `allow_foreground=True` | 已弃用，不启用旧的自动前台读 | 显式允许为观察恢复/激活原窗口；返回 preparation | 不获得 Windows 同等恢复能力 | [观察准备](../computer_use_engine/interaction/read/views/pipeline.py)、[Win Read][W-READ]；[观察准备合同](../tests/regression/test_compat_observation_preparation.py) |
| `visual='never'` | 不请求 OCR | 不请求 OCR | 无原生 OCR | [App.read][CLIENT]、[视觉读][T-VISUAL-READ] |
| `visual='auto'` | both 先看树再决定是否 OCR | 同左 | 共享参数存在，缺 OCR provider | tree 忽略 visual；image-only auto 不请求 OCR。此参数不是总会识字的保证。[App.read][CLIENT]；[视觉读绑定][T-VISUAL-READ] |
| `visual='always'` | image/both 请求 Vision | image/both 请求 Windows OCR，需语言与预算 | 缺 OCR provider，不会凭空生成视觉行 | tree 仍不请求 OCR；保留无 OCR 时的图像和缺口。[视觉读绑定][T-VISUAL-READ] |
| `ElementMatch` / `ElementPath` | 共享定位语法 | 同左 | 同左 | ElementMatch 可选 role/name/identifier；path 为字符串或匹配字典的列表；role 词规范化。实际命中依原生观察。[类型][API]、[查询](../computer_use_engine/interaction/query)；[接口一致性][T-PARITY] |
| `VisualRef(n)` / OCR 精确名称回退 | 有当前帧 OCR 时 | 有当前帧 OCR 时 | — 无视觉行来源 | 视觉 ref 不等于无障碍 ref；普通名称无法定位时，只在同窗口当前视觉索引精确且唯一匹配，歧义不猜。[App.element][CLIENT]、[视觉句柄][VISUAL]；[视觉索引][T-VISUAL] |

OCR 补充的是截图里的文字区域，不是新的无障碍控件。合成多个窗口时，视觉文字随各自像素缩放、层序与遮挡一起映射到最终画布；Mac/Win 有原生文字来源，Linux 没有，因此同一 visual 参数不意味着三端都生成视觉行。

`VisualRef(n)` 只有编号，`App.element(VisualRef(n))` 从该 App 当前保存的视觉索引取区域。已取得的 `VisualElement` 则保存其 `frame_id`，在 `click`、`scroll` 或取 `target` 前与 App 当前记录比较，不一致便在派发前报 `stale_frame`。显式 `App.read()` 开始时清空旧视觉证据，获得新的 OCR 索引后才重设；读取失败或没有保留 OCR 时，旧句柄也不能继续输入。编号重复不代表同一控件。

这不是自动屏幕内容检测：窗口里的内容自行变化，不会即时更新这个帧记录；写后观察走内部读取，也不会同步清空或重设原 App 的视觉索引。帧号取自 capture 元数据，不是对当前屏幕做像素比较，不能仅凭截图次数推定帧号变化。已取出的 `VisualElement.target` 还会按普通截图 Target 保留原图绑定，后续使用不再经过该视觉句柄的帧检查。需要新内容证据时，应显式重新读取并选择目标；SDK 不会先重做 OCR 再把旧区域自动改绑。实现见[App.read / App.element][CLIENT]、[视觉句柄][VISUAL]、[写后观察](../computer_use_engine/interaction/write/request/observation.py)、[合成 OCR](../computer_use_engine/interaction/read/acquisition/images/composite/visual_text.py)、[视觉索引](../computer_use_engine/visual/index.py)；已有覆盖见[合成图](../tests/regression/test_bounded_image_composition.py)、[索引][T-VISUAL]。

## Element 与 DragGesture

Element 仅由 App.element 的无障碍定位路线取得；不能普通构造。它与 VisualElement 的操作范围不同。

| ID / 调用 | macOS | Windows | Linux | 参数、结果与限制 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| E-01 `element.target`（只读） | 共享 | 共享 | 共享 | 返回原元素不可变 Target，不自动变成全局坐标、不新查对象 | [Element][CLIENT]、[Target][TARGET]；[范围][T-WINDOW] |
| E-02 `read(*, cursor=None)` | ✓ AX | ✓ UIA | ✓ AT-SPI | 返回该对象观察；cursor 使用同范围的返回值，不以读扩大旧对象绑定 | [Element][CLIENT]、[读管线][READ]；[cursor][T-CURSOR] |
| E-03 `read_text(*, cursor=None, length=4096)` | ✓ AX 文字/范围 | ✓ TextPattern 等可读 provider | ✓ AT-SPI Text | 返回 TextPage；length 1–16384。字段/provider 不完整时保留缺口，不声称 OCR 或全文完整 | [Element][CLIENT]、[文本读取](../computer_use_engine/interaction/read/text/agent.py)；[cursor][T-CURSOR] |
| E-04 `click(options=None)` | ✓ AX 动作与合格定向指针 | ✓ 合格 desktop_pointer 优先，独立 UIA 回退 | ✓ 等价唯一 Action；其他需 X11 | click 参数不保证 right/double click 原生语义；路线按目标实时资格选择 | [写管线][WRITE]、[点击选择](../computer_use_engine/interaction/write/routes/selection/passes/select_click_offer.py)；[Win优先级](../tests/unit_tests/test_windows_foreground_click.py) |
| E-05 `scroll(direction, *, pages=1)` | ✓ 定向滚轮/容器锚点 | ✓ ScrollPattern/容器与物理滚轮 | ✓ X11/XTEST | 目标/祖先滚动路线各有资格；不等同给任意对象调用滚动都可生效 | [滚动解析](../computer_use_engine/interaction/write/resolution/scroll.py)；[Win探针](../tests/manual/windows_element_scroll.py)、[Linux合同行为](../tests/regression/background/test_linux_intent_contracts.py) |
| E-06 `type_text(text, *, replace=False)` | ✓ AX/编辑器/定向输入 | ✓ ValuePattern、选区/分段替换、定向字符/SendInput | ✓ AT-SPI EditableText 或 X11 | replace 必须 bool；False 插入，True 全文替换，不是将“属性可写”一律等同正确人手输入；只读/保护/歧义目标可拒绝 | [Element][CLIENT]、[文本资格][T-TEXT]、[Linux 编码][T-LINUX-TEXT] |
| E-07 `paste(text)` | ✓ 条件恢复剪贴板 | ✓ 不恢复旧剪贴板 | ✓ X11 粘贴条件 | 同 A-11，但绑定该元素的接收者；VisualElement 无此能力 | [Element][CLIENT]、[M-PASTE]、[W-PASTE]、[L-PASTE]；[授权](../tests/regression/mcp/test_input_authorization.py) |
| E-08 `press_key(key)` | ✓ 定向接收链 | ✓ 焦点/窗口准备与 SendInput | ✓ X11/XTEST | 绑定原控件，派发前重查与配对清理；不把按键投给碰巧获得焦点者 | [Element][CLIENT]、[写路由][WRITE]；[原始准备](../tests/unit_tests/test_original_keyboard_preparation.py) |
| E-09 `focus()` | ✓ 合格 AX/编辑器准备 | ✓ UIA focus 与准备 | ✓ X11；可不依赖 XTEST | 需要对应目标支持；普通输入本身可完成必要焦点准备，不要求每次先显式 focus | [Element][CLIENT]、[写路由][WRITE]；[Linux 无XTEST焦点](../tests/regression/test_linux_focus_without_xtest.py) |
| E-10 `open_menu()` | ✓ AX 菜单机制 | ✓ 当前 UIA 等价菜单/展开动作 | ✓ AT-SPI Action，Wayland 可用合格动作 | 需要本控件当前暴露且等价的菜单动作；不是统一合成右键 | [Element][CLIENT]、[菜单解析](../computer_use_engine/interaction/write/resolution/passes/resolve_menu.py)；[显式动作](../tests/regression/test_linux_explicit_actions.py) |
| E-11 `perform_action(action)` | ✓ 当前 AX 动作 | ✓ 当前 UIA 动作 | ✓ AT-SPI Action | action 为非空、真实观察到的原生动作名；Linux 名称/描述须唯一，允许合格 Wayland 无障碍动作；不从另一后端照抄动作名 | [Element][CLIENT]、[写路由][WRITE]；[动作权限](../tests/regression/test_native_action_permissions.py)、[Linux动作](../tests/regression/test_linux_explicit_actions.py) |
| D-01 `gesture.move_to(target)` | ✓ | ✓ | ✓ X11 | Computer 或 App 创建的手势；Point/Element/Target 表示指针落点，不是对象最终位置。App 手势必须留在原窗口，元组取自原窗口最新交付图片；全局元组为系统屏幕坐标。已释放/到期或原连接更换后不得继续 | [DragGesture][CLIENT]、[App 定位][APP-DRAG]；[全局持按][T-HELD]、[窗口持按][T-APP-DRAG] |
| D-02 `gesture.release()` | ✓ | ✓ | ✓ X11 | 确认释放后幂等；失败保留清理证据。窗口定向 UP 始终给原接收者，不转投当前前台；手势终结不等于已证实控件收到 UP，结合 releaseDispatch 与实际状态判断 | [DragGesture][CLIENT]、[手势范围说明](app-drag.md)；[取消][T-HELD-CANCEL]、[窗口释放回执](../tests/native/NativeAppDragReleaseReceiptTest.swift) |
| D-03 `__enter__()` / `__exit__(...)` | ✓ | ✓ | ✓ X11 | `with computer.begin_drag(...) as g:` 或 `with app.begin_drag(...) as g:`；异常退出仍尝试释放；不延长绝对期限，不撤销先前动作 | [DragGesture][CLIENT]；[持按合同][T-HELD]、[窗口持按][T-APP-DRAG] |
| D-04 `gesture.status()` | ✓ | ✓ | ✓ X11 | 同一原生连接上的只读 DragState 采样，不输入、不截图、不续期；state 是 holding/released/expired/unknown，position 为原生屏幕坐标，remainingMs 是采样时剩余期限，不保证下一次调用时仍持按 | [DragGesture][CLIENT]、[状态合同](../computer_use_engine/protocol/drag.py)、[Win][W-DRAG] / [Linux][L-DRAG]；[反馈测试][T-FEEDBACK] |
| D-05 `gesture.move_and_observe(target, *, app=None, window=None)` | ✓ | ✓ | ✓ X11；取像仍需对应权限/能力 | 顺序完成一次 move、新窗口图、原生状态采样，返回 DragFeedback；全局手势须提供同 Computer 的 app，App手势默认原 app/window，不能换观察对象。正常组合不额外松手或续期；后续取像/状态失败保留已执行动作与 error.drag_feedback，不重放输入，取消/到期仍按清理合同处理 | [组合方法][CLIENT]、[MCP交付](../interface_adapter/mcp/drag_presentation.py)；[反馈测试][T-FEEDBACK]、[MCP交付合同][T-MCP-DRAG] |

全局 `Computer.begin_drag` 用于系统鼠标持按；`App.begin_drag` 用于原窗口定向配对。二者都允许“移动 → 收到新图 → 模型决定再移动或松开”，但 `holding` 不表示控件已经拖动成功。尤其 App 路线不改变全局按钮位，依赖该状态的浏览器/控件可能不接受；任务允许时须由调用方明确选择全局路线，SDK 不暗中升级。

三端独立清理路径也不同：macOS 由原生配对与期限调度处理；Windows 的稳定输入线程独立于可替换 UIA worker；X11 由独立输入进程及监督者处理期限/EOF。对应原生验证入口：[Swift 手势](../tests/native/NativeDragSessionTest.swift)、[Windows 全局/定向](../tests/native/windows/HeldDragTests.cs) / [App](../tests/native/windows/AppHeldDragTests.cs)、[Linux 全局](../os_adapter/linux/tests/test_held_drag.py) / [App](../os_adapter/linux/tests/test_app_held_drag.py) / [X11](../os_adapter/linux/tests/test_held_drag_x11.py)。这些入口与真实应用接受输入、业务结果完成是不同证据。

## VisualElement 与视觉索引

这些值来自 `App.read(visual=...)` 的同帧 OCR。VisualElement 没有无障碍身份或键盘接收者；Linux 当前无原生 OCR 视觉行，不能因公开类存在而标为已实现。

| ID / 成员 | macOS | Windows | Linux | 合同与限制 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| V-01 `ref` / `label` / `rect` / `confidence`（只读） | ✓ Vision | ✓ Windows OCR | — | 同一图像帧内的视觉编号、识别文字、原图像素矩形、provider 置信字段；confidence 不是业务成功率 | [VisualElement][VISUAL]、[视觉值](../computer_use_engine/visual/model.py)；[索引][T-VISUAL] |
| V-02 `target`（只读） | ✓ | ✓ | — | 先检查该句柄与 App 保存的 frame_id 一致，再将区域中心转为原图 Target；不自动重识别改绑，取得的 Target 沿普通截图坐标路线验证 | [VisualElement][VISUAL]；[索引][T-VISUAL] |
| V-03 `click(options=None)` | ✓ 定向指针 | ✓ SendInput | — | 当前视觉区域中心的 pointer 操作；要求图像映射已交付，不获得 AX/UIA action 能力 | [VisualElement][VISUAL]；[视觉读取][T-VISUAL-READ]、[索引][T-VISUAL] |
| V-04 `scroll(direction, *, pages=1)` | ✓ 指针滚轮 | ✓ 物理滚轮 | — | 对当前视觉区域中心滚动，不保证该文字区域是滚动容器 | [VisualElement][VISUAL]；[索引][T-VISUAL] |
| V-05 `read_text(*, length=4096)` | 共享，需已有视觉行 | 同左 | — 无来源 | 返回捕获时 OCR label 的前 length 字符，total 为 label 长度，next=None；不做实时原生查询或继续识字 | [VisualElement][VISUAL]；[索引][T-VISUAL] |
| V-06 `VisualIndex.element(ref)` | 共享值操作 | 同左 | 共享值操作；无原生OCR来源 | 索引字段为 frame_id/elements/truncated/source/detail；查本索引的 VisualElementInfo，找不到返回 None；不执行 UI 操作或重新采集 | [视觉值](../computer_use_engine/visual/model.py)；[索引][T-VISUAL] |
| V-07 `VisualElementInfo.center`（只读） | 共享值操作 | 同左 | 共享值操作；无原生OCR来源 | 从 rect 算原始图像像素中心；记录另有 ref/label/rect/source/confidence/frame_id | [视觉值](../computer_use_engine/visual/model.py)；[索引][T-VISUAL] |
| V-08 运行时的 `type_text` / `paste` / `press_key` / `focus` / `open_menu` / `perform_action` | — 显式拒绝 | — 显式拒绝 | — | 这些方法不在 VisualElement 的支持声明中；运行时存在是为返回明确 input_unavailable，不能算六项能力。需要先点击并重新取得真实无障碍接收者 | [拒绝实现][VISUAL]；[索引][T-VISUAL] |

## 观察、目录、回执与错误

这些是只读返回合同，三端共用数据形状；字段有值不等于各后端提供同等事实。它们不是应由模型构造的操作对象。

| ID / 类型或调用 | 三端范围 | 字段、语义与边界 | 实现 / 已有测试入口 |
| --- | --- | --- | --- |
| R-01 `Observation.read_details(*, element=None, cursor=None, length=4096)` | 共享 | 分页读取本次保留的原始详情/诊断；element 可限定本观察的元素编号，续 cursor 保留该范围；不新读原生、不更新观察基线；几何仍属原 screen/AX 坐标系 | [观察实现](../computer_use_engine/session/observation.py)、[类型][API]；[详情迁移](../tests/regression/test_migrated_read_details.py) |
| R-02 `Observation` | 共享 | text 为完整观察文字；MCP默认可交付diff；screenshot 可空；preparation 可空，visual 可空。图像、原生树与OCR缺口须分别解读 | [类型][TYPES]、[观察实现](../computer_use_engine/session/observation.py)；[效果交付](../tests/unit_tests/test_evidence_delivery_boundary.py) |
| R-03 `AppInfo` | 共享形状，目录范围依平台 | id/display_name/is_running/identifier/aliases；新增 visible_window_count（未知为 None）、window_titles（最多两个可见窗口短标题，公开摘要每个最多64字符）。标题不是完整窗口目录，不产生 window ref；identifier 可空，provider 不得据缺失字段猜平台应用身份 | [类型][TYPES]、[目录发现](../computer_use_engine/interaction/query/instances/pipeline.py)；[目录](../tests/regression/test_windows_application_directory.py)、[摘要合同](../tests/regression/test_compat_window_catalogue.py) |
| R-04 `WindowCatalogue` / `WindowChoice` / `WindowInfo` | Catalogue 仅 Mac 产生；choices 其他路径可用 | Catalogue 为 windows/stop_reasons；WindowChoice 为 app_id/window_ref/title/app_is_foreground；ActionResult.choices 的 WindowInfo 为 id/title。不要混用应用ref、窗口ref与Element ref | [类型][API]、[窗口登记](../computer_use_engine/session/windows.py)；[窗口目录](../tests/regression/test_compat_window_catalogue.py)、[窗口合同][T-WINDOW] |
| R-05 `TextPage` | 共享 | text/total/next；next 可空；cursor 只对相应源有效，total 的可知范围按读取合同 | [类型][API]；[文本cursor][T-CURSOR]、[详情](../tests/regression/test_migrated_read_details.py) |
| R-06 `ActionResult` | 共享，确认强度依路线 | target/intent/status/detail/impact；status 为 dispatched/verified。另有 observation、observation_status（available/partial/unavailable/not_requested）、observation_error、window_lifecycle、choices；观察失败不撤销输入、不抹掉回执，verified 也不是任意业务目标验收 | [结果](../computer_use_engine/session/results.py)、[类型][API]；[写后观察](../tests/regression/test_compat_postwrite_observation.py)、[回执交付](../tests/regression/background/test_mcp_receipt_output.py) |
| R-07 `ActionImpact` / `InputAttempt` | 共享形状 | global_input_allowed 与 attempts；每次尝试记录 route、declared_global_input、preparation_potential、foreground_requested、preparation_only、preparation、dispatch、cleanup、actual，区分准备与真正输入 | [类型][API]、[写进度](../computer_use_engine/interaction/write/progress.py)；[影响](../tests/unit_tests/test_evidence_delivery_boundary.py) |
| R-08 `PreparationImpact` / `InputEffect` / `ActualInputImpact` | 共享形状，后端事实可未知/部分 | 准备涉及 mouse/keyboard/activation/clipboard；实际影响记录 stage/device/transport/mechanism/state，coverage/effects/foreground_changed/clipboard_restoration/foreground_restoration/omitted_effects。Windows粘贴不恢复旧值不能被通用 restoration 字段掩盖 | [类型][API]、[全局影响][GLOBAL]；[返回字段一致性][T-PARITY] |
| R-09 `ObservationError` / `ComputerUseError` | 共享 | error 有 code/effect/target/detail/impact 与可选 action_receipt/scope_cleanup；保留写后观察、session_usable、窗口生命周期及 choices。effect=possible/partial 不应盲重试，清理未知时按回执处理 | [错误](../computer_use_engine/errors.py)、[类型][API]；[回执一致性][T-PARITY]、[不重放](../tests/unit_tests/test_write_replay.py) |
| R-10 基础类型与版本 | 共享 | `Point/View/Direction/Button`、`ElementMatch/ElementPath/ElementSelector`、ClickOption、VisualRef；`__version__` 为包版本，不能单独证明驱动或部署源码版本 | [导出][EXPORTS]、[类型][API]、[运行来源](../computer_use_engine/runtime_provenance.py)；[表面一致性][T-PARITY] |
| R-11 `DragState` | 共享，依原生持按能力采样 | gestureId、state、remainingMs、timeoutMs、endReason、position、sampledAtUptimeMs；可选 scope（global/app）与 releaseDispatch。unknown 不编造时间/位置；App的 released/expired 表示配对已终结，不一定证实UP送达，应结合releaseDispatch及界面判断 | [类型][API]、[状态解码](../computer_use_engine/protocol/drag.py)；[反馈合同][T-FEEDBACK]、[窗口持按][T-APP-DRAG] |
| R-12 `DragFeedback` | 共享，执行/观察依后端 | action、observation、gesture、observation_error、gesture_error 分开保存；后缀失败仍保留前面的动作。异常路径可在 error.drag_feedback 取得部分证据；不要把图像存在或holding当业务成功 | [类型][API]、[组合实现][CLIENT]；[反馈合同][T-FEEDBACK]、[MCP交付][T-MCP-DRAG] |

## MCP：模型实际发现的两个工具

基础 stdio MCP 的 `tools/list` 仍只有下列两工具。分段拖动、状态和经验调用都通过其中的普通 Python 执行与结果交付；没有另一个 `computer_use_drag` 工具。`route_task` 是参考 Agent 可选工具，不是第三个基础 MCP 工具。传输层的取消、进度、资源、活动范围元数据也不另算模型工具。

| ID / 工具 | macOS | Windows | Linux | 参数与行为 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| MCP-01 `computer_use(code, title?)` | 共享接入，执行依后端 | 同左 | 同左 | code 必填非空、最长 65536；title 可选非空、最长 200；拒绝多余字段。持久 Python 命名空间预置 computer/print/print_image，以及 ClickOption/ComputerUseError，支持跨调用变量。默认 computer 接入已发布经验库；结构化回执可含 observed_control（原观察里的角色/名称/标识等目标证据）；拖动反馈即使赋值给变量也交付图片/状态/部分效果，仍需模型决定后续动作 | [schema/服务][MCP]、[命名空间](../interface_adapter/mcp/runtime.py)、[回执](../interface_adapter/mcp/receipts.py)；[工具公开合同][T-PUBLIC]、[命名空间与签名][T-PARITY] |
| MCP-02 `computer_use_reset()` | 共享 | 共享 | 共享 | 无参数；清理当前 Python 执行会话/采集流，后续重新建立；不是撤销之前的 UI 操作或文件改动 | [服务][MCP]、[会话](../interface_adapter/mcp/session.py)；[宿主退出](../tests/unit_tests/test_host_shutdown.py)、[worker同步](../tests/regression/compatibility/test_mcp_worker_sync_runtime.py) |

`print()` 与 `print_image()` 是此命名空间的输出帮助函数，不是原生后端API。SDK同步调用与 MCP Python代码中变量保留也是共享接入行为，不可据此声称某端实现了持按或 OCR。MCP Apps 中的实时预览供用户观看，模型仍通过实际观察调用收到图像。`move_and_observe` 的截图由普通 MCP 图像通道交付，不用用户预览代替。经验发现和调用记录见 X 表。

## 应用经验：保存、发现和复用

一次成功的操作可整理为带业务参数的同步 App 子类方法，后续会话按应用身份复用，而不必每次重新探索全部界面。当前框架提供本地编辑、独立结果检查、固定版本发布和回退；它不自动把任意脚本变成可靠方法，也不把一个系统上的经验视为三端通用。

经验按 `<经验目录>/<macos|windows|linux>/<应用ID>/` 存放，默认目录为 `~/.computer-use/experiences`，可用 `COMPUTER_USE_EXPERIENCE_DIR` 配置。普通任务先查找/调用相关已发布方法；只有用户请求保存或修订流程时，才进入编辑、验证和发布步骤。具体操作指引由 C-17 或包内 [compile-app 指南](../computer_use_engine/skills/compile-app/SKILL.md)提供。

| ID / 入口 | 三端范围 | 参数、行为与限制 | 实现 / 已有测试入口 |
| --- | --- | --- | --- |
| X-01 `ExperienceLibrary(root=None, *, platform=None, on_bind=None, on_call=None)` | 共享框架，经验按系统分目录 | 从 `computer_use.compile` 导入；root 默认按环境变量/用户目录，platform 默认当前系统；回调用于发现提示与方法调用记录。不建立桌面连接 | [导出](../computer_use_engine/compile/__init__.py)、[store](../computer_use_engine/compile/store.py)；[经验可靠性][T-EXPERIENCE] |
| X-02 `library(selector)`（`__call__`） | 共享 | 稳定应用ID唯一命中时返回已发布 App 子类，无匹配/歧义/损坏时返回None并保留普通App路径；仅显示名/alias命中可提示规范ID，不直接把代码挂到未确认应用上。用于 `Computer(app_provider=library)` 或 `Subclass.from_app(已选app)` | [provider](../computer_use_engine/compile/store.py)、[绑定][CLIENT]；[复用与错误接收者拒绝][T-EXPERIENCE] |
| X-03 `library.mentioned(query)` | 共享 | 只返回 query 实际提到的应用及其已发布方法签名/摘要；读取目录卡片，不启动driver、不导入经验代码；不是运行或验证这些方法 | [检索](../computer_use_engine/compile/store.py)；[旧卡片发现][T-EXPERIENCE] |
| X-04 `library.active(key)` / `matches(selector)` | 共享本地查询 | active 返回该应用当前发布卡片或None；matches按ID/aliases返回候选卡片。卡片含 app、class_name、revision、methods、aliases；是否可绑定仍按X-02判断 | [store](../computer_use_engine/compile/store.py)；[文件与版本][T-COMPILE] |
| X-05 `library.app_directory(key)` / `snapshot(key, revision)` / `load_class(card)` | 共享库辅助入口 | 定位应用目录/固定SHA256版本并加载校验后的源码；load_class不执行具体业务方法，但会导入该经验模块。普通接入通常只需X-01～03，不能用这些辅助函数绕过发布流程 | [store](../computer_use_engine/compile/store.py)、[source](../computer_use_engine/compile/source.py)；[经验可靠性][T-EXPERIENCE] |
| X-06 `computer-use://experience/catalog{?text}`（MCP资源模板） | 共享接入 | text 为本轮提到的应用，返回相同的签名/摘要列表；资源不是第三个MCP工具。默认MCP的 computer 带经验provider，可用 `COMPUTER_USE_EXPERIENCE_DISABLED=1` 关闭自动装载与目录提示 | [资源](../interface_adapter/mcp/preview/resources.py)、[命名空间](../interface_adapter/mcp/runtime.py)；[普通MCP复用][T-EXPERIENCE] |
| X-07 `main(argv)` / `compile_skill_directory()` | 共享宿主辅助 | `computer_use.compile.__main__.main` 运行CLI-08同一组命令并返回字符串；在computer_use Python工具内需同worker进程调用，保留该worker输入策略/生命周期/回执。`computer_use.skills.compile_skill_directory` 返回包内Skill目录，不执行保存流程 | [module CLI](../computer_use_engine/compile/__main__.py)、[Skill定位](../computer_use_engine/skills/__init__.py)；[文件CLI合同][T-COMPILE] |

验证时，`check(app, result, args)` 独立读取UI结果；使用 `--output FILE` 时按真实文件字节检查。`select_app(computer)` 可在该次新的SDK会话中选定确切文档/窗口，候选方法和检查共用这个原App。发布只激活已检查的固定源码版本，检查受本次改动影响的方法，保留失败/未完成状态与并发版本冲突；不再次执行桌面操作。

若方法已返回而检查失败，同源码、方法和参数的再次verify可重查记录结果；执行中断或结果不可恢复时先核实际效果，`--rerun`才明确开启一次新执行。发布记录不是未来每次业务调用的成功承诺。MCP用 `_meta["computer-use"]["experienceCalls"]` 记录应用、方法、版本、调用状态；`succeeded`仅说明方法正常返回，仍应检查实际任务结果。

## 工作区程序：宿主显式准入、执行与验收

本节对应 CMP-04，入口来自 `computer_use.programs.artifact/admission/pipeline/model` 子模块，未从 `computer_use` 根包或 `computer_use.programs.__init__` 直接导出。它维护工作区程序产物及其准入和执行合同；与上节应用方法经验库独立。三端共享 Python 合同，程序内的实际桌面操作依后端；宿主须自行接入产物、事件与验收，不表示默认 Agent 已经会自动生成或调用程序。受审 Python 程序仍是可信代码，不构成安全沙箱。

| ID / 宿主入口 | 三端范围 | 参数、行为与限制 | 实现 / 已有测试入口 |
| --- | --- | --- | --- |
| P-01 `Artifact.read(path)`；`.manifest` / `.definition` / `parameters(values)` / `expectation(values)` | 共享产物合同 | 从所选目录读取 `manifest.json` 和 `program.py`，核对 `computer-use.program.v1`、参数/验收范围及源码摘要；definition 同时绑定执行/验证/准入实现摘要。只读取并验证产物，不执行程序 | [artifact](../computer_use_engine/programs/artifact.py)；[产物测试](../tests/unit_tests/test_program_artifacts.py)、[产物回归](../tests/regression/test_program_artifacts.py) |
| P-02 `Registry(path)`；`register` / `review_packet` / `admit` / `withdraw` / `select` | 共享本地准入库 | SQLite 保存不可变程序版本与准入状态；`assign_instance` / `reserve_attempt` / `record_evidence` 分开登记数据集、执行尝试和证据。`admit(program_id, version, HumanReview(...))` 要求人类明确授权与当前证据包摘要，含完整记录、独立正例和拒绝负例；漂移会使版本失效，`select(definition)` 仅允许 admitted。不是无须宿主参与的自动批准 | [admission](../computer_use_engine/programs/admission.py)；[准入测试](../tests/unit_tests/test_program_admission.py)、[准入回归](../tests/regression/test_program_admission.py) |
| P-03 `await execute(artifact_path, computer, parameters, observe_environment, *, emit, checkpoint, registry=None, development=False, timeout_s=30)` | 共享执行器；动作依后端 | 从 `programs.pipeline` 导入；期限为大于0且不超过120秒。默认先验证参数及 Registry 准入，再加载核过摘要的源码并调用 `async run(context, computer, parameters)`；`development=True` 是宿主显式允许候选测试，不由缺少准入库推断。返回 ProgramResult，异常/取消保留状态和已确认进度，不自动重放 | [pipeline](../computer_use_engine/programs/pipeline.py)；[运行测试](../tests/unit_tests/test_program_runtime.py)、[取消合同](../tests/regression/compatibility/test_program_cancellation_contract.py) |
| P-04 `await context.step(name, operation, *, write=False)` / `context.check(condition, value, **evidence)` | 共享调用内步骤合同 | context 由执行器提供；步骤在原任务内串行，使用同一期限与事件/交付检查。check 使用 TRUE/FALSE/UNKNOWN，非 TRUE 或已有失败会停止后续步骤；写步骤保留回执。不能把同一 context 跨任务并行使用，也不能吞掉失败后继续写入 | [ProgramContext](../computer_use_engine/programs/pipeline.py)；[运行测试](../tests/unit_tests/test_program_runtime.py) |
| P-05 `Check(condition, value, scope, evidence, observed_at_s)` / `conclude(result, acceptance)` | 共享独立验收合同 | 从 `programs.model` 导入；Check 为三值结果。宿主在程序返回后，以匹配执行ID、范围、预期摘要和时间的独立证据调用 conclude，只能收尾一次、不再执行动作；仅 awaiting_acceptance 可按 TRUE/FALSE/UNKNOWN 转为成功/失败/未确认，超期或已失败/取消不能被正确产物改写为成功。ProgramResult 不是恢复执行 token | [model](../computer_use_engine/programs/model.py)；[运行与验收](../tests/unit_tests/test_program_runtime.py)、[产物/准入](../tests/unit_tests/test_program_artifacts.py) |

## 宿主接入与平台 helper

这些供嵌入宿主使用，和 `computer_use` 根包的稳定操作对象分开。macOS 原生进程启动、RPC begin/execute/inspect 等内部实现不另列为公开调用。

| ID / 入口 | macOS | Windows | Linux | 重要参数与边界 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| H-01 `computer_use.native.macos_app.prepare_window_sharing(computer, windows, *, timeout=120)` | ✓ macOS 15.2+ picker | — | — | 新 Computer 的同一长连接，宿主提供明确 `(WindowServer WID, PID)` 对并让用户确认；不是 SDK window ref，timeout 为正有限秒数；授权限该驱动会话/窗口 | [helper](../computer_use_engine/native/macos_app.py)、[构建说明](build-from-source/macos.md#由宿主预选取像窗口)；[picker桌面合同](../tests/regression/desktop/test_background_public_contract.py) |
| H-02 `computer_use_mcp.preview.window_preview(computer)` | ✓ SCK 帧源 | ✓ WGC 帧源 | — 无原生 producer | 异步上下文，首次读写前进入；每个 Computer 同时一个预览 owner；仅借用SDK连接与执行器；Mac可为同应用多窗/获授权单窗，Win为单窗 | [SDK preview](../interface_adapter/mcp/preview/sdk.py)；[嵌入生命周期](../tests/unit_tests/test_embedded_window_preview.py)、[SDK隔离](../tests/unit_tests/test_preview_sdk_isolation.py) |
| H-03 `PreviewStream.local_url()` / `frames()` / `snapshot(after=None)` / `close()` | 共享，需帧源 | 同左 | △ 展示代码存在，无原生帧源 | async URL给同机viewer/宿主代理；frames为最新帧异步流；snapshot返回generation/sequence/name/available/image；close清资源。远端交付走宿主已授权通道，URL与帧不是模型自动观察 | [流](../interface_adapter/mcp/preview/stream.py)；[流交付](../tests/unit_tests/test_preview_stream_delivery.py)、[生命周期](../tests/unit_tests/test_preview_host_lifecycle.py) |
| H-04 JS `ComputerUsePreview.mount(container, source, options?)` → `dispose()` | 共享，需帧源 | 同左 | △ 缺原生帧源 | `@openjiuwen/computer-use-preview` 播放器；source可为 mcpPreview(client) 或 mediaPreview(url, fallback)；MCP资源桥与同机媒体流分开，不提供输入控制 | [player.js](../interface_adapter/mcp/preview/player.js)、[用法](mcp.md#在-mcp-apps-宿主中显示窗口预览)；[预览交付](../tests/regression/test_preview_delivery.py) |
| H-05 MCP活动范围元数据 `computer-use-activity-scope` | ✓ 原生活动/前台归还扩展 | 共享传输，无Mac同等扩展 | 同Win | 宿主限定一次任务的活动范围；`id`为UUID，结束请求`end=True`且不带代码。不是 third tool，也不把前台归还推广为三端保证 | [服务][MCP]、[会话活动](../computer_use_engine/session/operations.py)；[宿主活动](../tests/regression/background/test_host_activity_scope.py) |

### 参考 DeepAgent 接口

`computer_use_agent` 是可选装配层。模型配置、工具循环和 SDK执行各有责任，接入不能补出后端未实现的能力。

| ID / 入口 | 三端范围 | 重要参数与行为 | 实现 / 已有测试入口 |
| --- | --- | --- | --- |
| AG-01 `create_agent(model, **kwargs)` / `ComputerUseAgent(model, *, config=None, card=None, rails=None, on_event=None, stderr=None, **kwargs)` | 共享装配 | model 为 openJiuwen Model；config控制MCP连接、迭代/上下文、可选路由与桌面诊断；追加tools/rails沿框架合同，不是新增原生入口 | [agent](../computer_use_agent/agent.py)、[用法](deepagent.md)；[Agent测试](../tests/unit_tests/agent/test_agent.py) |
| AG-02 `await agent.invoke(inputs, session=None)` / `agent.stream(inputs, session=None, stream_modes=None)` | 共享 | inputs通常含query/conversation_id；stream为异步输出流，活动范围跨工具调用保留；图片仍需宿主/模型支持 | [agent](../computer_use_agent/agent.py)；[Agent测试](../tests/unit_tests/agent/test_agent.py) |
| AG-03 `await agent.compact(session=None, *, conversation_id=None)` / `close()` / async context | 共享 | compact调用框架上下文压缩；close清理toolkit；`async with`承担会话结束清理，不撤销UI效果 | [agent](../computer_use_agent/agent.py)；[多轮/压缩](../tests/unit_tests/agent/test_agent.py) |
| AG-04 `ComputerUseToolkit(config=None, *, on_event=None, stderr=None)` / `.tools` / `.system_prompt` | 共享 | 给已有DeepAgent装配工具与提示；routing.enabled时可追加参考宿主的route_task；基础MCP仍只有两工具 | [toolkit](../computer_use_agent/toolkit.py)；[工具图片交付](../tests/unit_tests/agent/test_agent.py)、[路由](../tests/unit_tests/agent/test_routing_agent.py) |
| AG-05 `await toolkit.call(name, inputs)` / `reset()` / `close()` / async context | 共享 | call转发工具与回执；reset调用MCP reset；close取消当前调用并释放连接/注册资源；不自动重放 | [toolkit](../computer_use_agent/toolkit.py)；[Agent取消/关闭](../tests/unit_tests/agent/test_agent.py) |
| AG-06 `toolkit.check_desktop()` / `route_task(inputs)` | 共享策略，执行依环境 | 均为 async；check_desktop 是可选一次目录诊断。route_task 选择注册 GUI/CLI/API 路径，SDK 模板是其代码执行形式，参数 task/app/arguments/subtasks/choose；输出分开记录 routing_status、selection、outcome、next，completed 仅指路由正常返回，outcome.success=null 表示未知/未执行。GUI fallback 只返回应继续 GUI 的选择，不代表已执行 GUI 任务 | [toolkit](../computer_use_agent/toolkit.py)、[路由设计](design/multi-path-routing.md)；[路由输出合同](../tests/unit_tests/agent/test_route_output_contract.py) |
| AG-07 `AgentConfig` / `McpConfig` / `RoutingConfig` | 共享；活动暂停探针平台有差异 | AgentConfig：allow_global_input/mcp/max_iterations/context_window/workspace/routing/check_desktop/pause_on_user_input；McpConfig：command/args/env/cwd；RoutingConfig管理路径、阈值、破坏操作许可、权重和记账。Mac/Win有活动探针，Linux依X11/libXss，Wayland无同等探针 | [config](../computer_use_agent/config.py)、[activity](../computer_use_agent/activity.py)；[Agent测试](../tests/unit_tests/agent/test_desktop_agent.py)、[路由](../tests/unit_tests/agent/test_routing.py) |

## 已注册 CLI 入口

仅列[pyproject.toml](../pyproject.toml)注册的六个命令及影响行为的重要选项；内部 worker 开关不作为产品CLI。`--help` 可查完整命令解析；本次未执行这些命令。

| ID / 命令 | macOS | Windows | Linux | 参数与边界 | 实现 / 已有测试入口 |
| --- | --- | --- | --- | --- | --- |
| CLI-01 `computer-use-mcp` | ✓ | ✓ | ✓ 图形会话 | stdio服务；`--allow-global-input` / `--no-allow-global-input`；`--agent-display-name`影响Windows活动横幅；`--desktop main`默认。isolated相关选项见下行 | [CLI解析][MCP]；[输入授权](../tests/regression/mcp/test_input_authorization.py)、[MCP Apps](../tests/unit_tests/test_mcp_preview_app.py) |
| CLI-02 `computer-use-mcp --desktop isolated` | — | ✓ child session | — | `--isolated-preview visible/hidden`、`--isolated-size 1872x1248`、`--isolated-topmost`、`--isolated-timeout 120`；尺寸至少320×240、超时至少10秒；需已登记凭据/启动任务。只隔离输入桌面，不隔离文件或凭据 | [MCP解析][MCP]、[隔离实现][ISOLATED]；[隔离合同][T-ISOLATED] |
| CLI-03 `computer-use-isolated setup/enroll/status/clean` | — | ✓ | — | setup配置child session/多会话策略、登记凭据及一次启动任务；enroll可`--force`，status检查，clean删除相应凭据/任务/会话状态。均可`--state-dir`；setup的`--restart-term-service`会断开RDP，应由操作者明确选择；同用户不可并行多个此模式 | [隔离管理][ISOLATED]、[指南](mcp.md#5-独立桌面模式windows)；[隔离合同][T-ISOLATED] |
| CLI-04 `computer-use-build [--protocol-version 6]` | ✓ 本机Swift驱动 | ✓ 本机C#驱动 | ✓ 后端wheel/系统依赖 | 构建/准备协议6资源，不验证桌面访问。SDK/Rust wheel编译与原生驱动打包分别核对；成功安装不能代替原生验收 | [native.py][NATIVE-CLI]、[构建指南](build-from-source.md)；[Win构建](../tests/regression/test_windows_native_build.py)、[打包](../tests/unit_tests/test_bundled_backend.py) |
| CLI-05 `computer-use-permissions [--request] [--protocol-version 6]` | ✓ 检查/打开授权引导 | ✓ 交互桌面/完整性信息 | ✓ 图形会话/观察资源诊断 | request不等于自动授予系统权限；Windows ready不是逐操作许可；Linux ready指观察资源，不保证所有输入路线，request不切桌面模式 | [native.py][NATIVE-CLI]；[Win权限](../tests/regression/test_windows_permissions.py)、[Linux会话合同](../tests/regression/test_linux_unified_pipeline.py)（非权限命令完整验收） |
| CLI-06 `computer-use-linux-session` | — | — | ✓ | 在目标图形用户终端生成会话launcher，带入display/图形D-Bus等环境；登出或换会话后重生成。不创建隔离桌面、不把Wayland变为X11 | [launcher][NATIVE-CLI]；未找到独立 launcher 自动测试；图形会话/环境需按[运行指南](build-from-source.md)另验 |
| CLI-07 `computer-use-agent [task]` | 共享Agent，执行依后端 | 同左 | 同左 | task省略进入对话；`--config/--init-config/--model/--provider/--api-base`、全局输入bool开关、`--desktop-check`、`--pause-on-user-input`、`--max-iterations/--debug`。模型配置不属于原生后端接口 | [Agent CLI](../computer_use_agent/cli/main.py)；[CLI测试](../tests/unit_tests/agent/test_cli.py) |

CLI-01/02 是同一个已注册命令的两个运行模式，所以表有七行、注册命令仍为六个。

### 经验模块命令

以下不是新增的 `project.scripts` 可执行文件；使用安装SDK的Python执行 `python -m computer_use.compile`，或X-07同进程调用。

| ID / 命令 | 三端范围 | 参数与行为 | 实现 / 已有测试入口 |
| --- | --- | --- | --- |
| CLI-08 `python -m computer_use.compile skill/path/verify/publish/rollback` | 共享框架，执行方法依目标后端 | `skill`返回包内Skill目录；`path APP [--onto REV]`定位/首次初始化可编辑源码；`verify APP METHOD --args JSON --check FILE [--output FILE] [--rerun]`运行或重查独立验证；`publish APP REV [--alias NAME] [--remove METHOD]`激活检查过的精确版本；`rollback APP REV`切回已发布版本。path/publish/rollback不执行应用任务，verify会实际执行候选方法 | [模块解析](../computer_use_engine/compile/__main__.py)、[验证](../computer_use_engine/compile/verification.py)、[发布/回退](../computer_use_engine/compile/workspace.py)；[跨进程文件合同][T-COMPILE]、[失败/复用合同][T-EXPERIENCE] |

## 当前仍未覆盖的接口与明确非目标

| 条目 | macOS | Windows | Linux | 维护处理 |
| --- | --- | --- | --- | --- |
| 专用 `computer_use_drag` MCP工具 | — | — | — | 当前仍通过两通用MCP工具调用Python SDK手势方法，已有状态/反馈交付；不得把缺少专用工具误解为缺少拖动能力 |
| Linux `Computer.paste`、Wayland通用图像/合成键鼠、原生实时预览 | 不适用 | 不适用 | — | 保留App/Element合格AT-SPI动作/编辑与X11路线，不能用另一条可行路线推断这些入口已支持 |
| `Window`公开操作对象、公开异步await兼容、直接native RPC | — | — | — | 当前公开对象为Computer/App/Element，窗口按ref限定；SDK公开方法同步。RPC/worker是实现合同，不要求普通调用者编排 |

## 维护检查

1. 改动公开声明或实际导出时，同时核对此清单对应调用、重要参数、三端行为和返回字段；`App` 子类新增绑定也是共享接口变更，须核对仍保留原句柄的观察/输入上下文。
2. 单端实现变更逐项更新支持状态；动态能力、图形会话、授权、目标资格和明确拒绝分开记录。不能因 public stub 中出现方法就把三端改为✓。
3. 维护“实现链接 + 已有测试入口 + 本次实际运行结果”。表面/签名一致性、fake provider、原生合同、平台实机和自然任务验收分别记录，不相互代替。
4. UI真实验收从普通用户入口和自然任务query开始，并核对实际页面、执行回执、最终产物；定向探针用于复现/排障时单列证据范围。
5. 全量审计固定一次develop SHA；未合入候选只放缺口表。功能正式合入后更新[能力树](backend-feature-tree.md)与本清单，不为分支一般前进反复重做验证。

[API]: ../computer_use_engine/__init__.pyi
[EXPORTS]: ../computer_use_engine/__init__.py
[CLIENT]: ../computer_use_engine/client/computer.py
[PARAM]: ../computer_use_engine/client/parameters.py
[VALID]: ../computer_use_engine/protocol/validation.py
[TARGET]: ../computer_use_engine/client/targets.py
[TYPES]: ../computer_use_engine/types.py
[EXEC]: ../computer_use_engine/client/execution.py
[SCOPE]: ../computer_use_engine/interaction/agent/scope.py
[DIRECTORY]: ../computer_use_engine/interaction/read/acquisition/directory/service.py
[READ]: ../computer_use_engine/interaction/read
[WRITE]: ../computer_use_engine/interaction/write
[GLOBAL]: ../computer_use_engine/interaction/global_input.py
[UI]: ../computer_use_engine/interaction/write/ui/pipeline.py
[VISUAL]: ../computer_use_engine/client/visual.py
[MCP]: ../interface_adapter/mcp/server.py
[ISOLATED]: ../interface_adapter/mcp/isolated.py
[NATIVE-CLI]: ../scripts/native.py
[M-DRIVER]: ../os_adapter/macos/Sources/Runtime/Driver.swift
[M-READ]: ../os_adapter/macos/Sources/Read
[M-PASTE]: ../os_adapter/macos/Sources/Control/PasteboardTransaction.swift
[W-WRITE]: ../os_adapter/windows/Sources/Control/NativeExecution.cs
[W-READ]: ../os_adapter/windows/Sources/Read/NativeRead.cs
[W-PASTE]: ../os_adapter/windows/Sources/Control/NativePaste.cs
[L-READ]: ../os_adapter/linux/src/computer_use_linux/read
[L-GLOBAL]: ../os_adapter/linux/src/computer_use_linux/control/native_global_input.py
[L-PASTE]: ../os_adapter/linux/src/computer_use_linux/control/native_paste.py
[T-PARITY]: ../tests/regression/background/test_background_interface_parity.py
[T-PUBLIC]: ../tests/regression/desktop/test_background_public_contract.py
[T-EXEC]: ../tests/unit_tests/test_execution_session.py
[T-WINDOW]: ../tests/regression/test_d35_app_window_api.py
[T-GLOBAL]: ../tests/regression/test_global_input_foundation.py
[T-IMAGE]: ../tests/regression/compatibility/test_mcp_image_delivery_coordinates.py
[T-HELD]: ../tests/regression/test_held_drag.py
[T-HELD-CANCEL]: ../tests/regression/test_held_drag_cancellation.py
[T-CURSOR]: ../tests/regression/test_text_cursors.py
[T-TEXT]: ../tests/regression/test_text_qualification_boundaries.py
[T-LINUX-TEXT]: ../tests/regression/test_linux_ascii_text_codec.py
[T-VISUAL]: ../tests/unit_tests/test_visual_index.py
[T-VISUAL-READ]: ../tests/regression/test_visual_read_query_binding.py
[T-ISOLATED]: ../tests/unit_tests/test_isolated_desktop.py
[APP-DRAG]: ../computer_use_engine/client/app_drag.py
[W-DRAG]: ../os_adapter/windows/Sources/Control/NativeDragSession.cs
[W-APP-DRAG]: ../os_adapter/windows/Sources/Control/NativeAppDragInputWin32.cs
[L-DRAG]: ../os_adapter/linux/src/computer_use_linux/control/native_drag_session.py
[L-APP-DRAG]: ../os_adapter/linux/src/computer_use_linux/control/native_app_drag.py
[T-APP-DRAG]: ../tests/regression/test_app_held_drag.py
[T-FEEDBACK]: ../tests/regression/test_drag_feedback.py
[T-MCP-DRAG]: ../tests/regression/test_mcp_drag_publication.py
[T-EXPERIENCE]: ../tests/unit_tests/test_experience_reliability.py
[T-COMPILE]: ../tests/unit_tests/test_compile_files.py

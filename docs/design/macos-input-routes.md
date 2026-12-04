# macOS 双桌面的输入路线与模块边界

A 指用户的共享桌面，B 指 Agent 的独立桌面。设计基线是 `dad5695b` 加可选独立桌面初版。公开的同步 SDK 为两个桌面提供相同的 App 和 Element 接口。B 通过 `AgentComputer.start()/stop()` 单独管理。原型与实机证据见[双桌面设计](macos-isolated-desktop.md)和[单机验收记录](../macos-agent-desktop.md)。

## 决策

**调用对象决定桌面，调用方法决定操作语义。** `App` 和 `Element` 承诺操作绑定对象，`Computer` 的输入方法显式请求全局键鼠。按这两个维度组合三条执行路线。一个输入请求只进入其中一条。握手时确定全局事件端点。A 的 HID 输入沿用派发时的系统位置和焦点，B 则固定并持续核验其独立登录会话。

| 调用 | 谁负责选路与准备 | 派发 |
| --- | --- | --- |
| A 的 `app` / `element` | 现有定向输入引擎。按控件能力选择合格机制，负责后台优先、必要激活、有限恢复和前台归还 | 由选中的既有机制完成 |
| A 或 B 的 `Computer.click/scroll/drag/press_key/…` | 共用显式全局输入模块。裸坐标作用于屏幕，裸按键进入当前焦点。带窗口目标的显式点击仍按原合同置前原窗口、重新取点 | 当前 Computer 的全局事件端点 |
| B 的 `app` / `element` | B 的前台对象输入模块。保存原目标，在 B 内准备窗口或接收者，按本次意图选择等价的前台手势并复核 | B 的全局事件端点 |

例如 `field` 来自 B 时，`agent_computer.click(target=field)` 和 `field.click()` 都可以在 B 发出鼠标按下和释放。前者描述向一个已定位的目标显式点击，后者还承担元素身份与对象操作的合同。这个区别决定了控件级检查应该放在哪里。

```mermaid
flowchart LR
    Obj["App / Element 写入"] --> Req["公共对象请求、目标绑定"]
    Req -->|"A 控制器"| A["现有定向输入引擎"]
    Req -->|"B 控制器"| B["B 前台对象执行"]
    Comp["Computer 显式输入"] --> G["直接全局执行"]
    B -->|"已准备的手势"| P["事件编码、顺序、配对释放"]
    G --> P
    A -->|"采用键鼠的定向路线"| P
    P -->|"定向事件"| D["原窗口或进程"]
    P -->|"全局事件"| E["握手绑定的 A HID 或 B 会话端点"]
```

图中箭头表示调用关系。事件序列使用调用方传入的派发与释放函数，目标选择始终归所属路线。A 的辅助功能动作直接由定向引擎完成。

## 两处分流，各自只做一次决定

**Python 在创建控制器时选定对象写入路线。** `session_controller` 为 A 装配 `DirectedObjectWrite`，为 B 装配 `IsolatedObjectWrite`。公共的 `ControllerWritePipeline` 负责校验句柄归属、解析窗口、分配预算和发布回执。直接操作和需要先核对窗口的操作都交给同一个已装配的执行节点。A 节点在需要时创建定向引擎，负责它自己的候选机制与恢复。B 节点把原对象和剩余预算交给 B 驱动。两个节点分别出现在执行追踪中。每个桌面有独立的控制器、句柄代次和缓存。[会话装配](../../computer_use_engine/client/factory.py) · [公共对象入口](../../computer_use_engine/interaction/write/request/pipeline.py) · [A 定向写入](../../computer_use_engine/interaction/write/engine.py) · [B 前台写入](../../computer_use_engine/interaction/write/request/isolated.py)

**Swift 在原生写入入口分派全局请求。** 普通全局参数和 `windowPoint` 进入 `NativeGlobalInputUnit`。带 `isolatedTarget` 的请求进入 `IsolatedTargetInput`，由该模块核对 B 端点、原会话和绑定范围，再按对象语义准备指针或键盘接收者。普通定向写仍由 `NativeClickPipeline` 等已有机制执行。三条路线共用原生操作生命周期，调用预算和清理责任一直贯穿到最后一个事件。[原生分派入口](../../os_adapter/macos/Sources/Control/Write/NativeWritePipeline.swift) · [直接全局输入](../../os_adapter/macos/Sources/Control/NativeGlobalInputUnit.swift) · [B 前台对象输入](../../os_adapter/macos/Sources/Control/IsolatedTargetInput.swift)

线协议继续使用现有的 `globalInput=true`、`windowPoint`、`isolatedTarget` 与 B 的 `nativeIsolatedDesktopV1` 能力。普通连接拒绝 B 专属对象报文。显式全局输入保留各平台已有的逐意图能力协商，包括 Windows 的窗口绑定点击及旧驱动的截图坐标路线。应用读取、按需启动、`reopen()` 和 B 的 `start/stop/close` 由各自现有入口管理。这次重构沿用当前的启动激活策略。[全局输入与旧驱动](../../computer_use_engine/interaction/global_input.py) · [输入协议](../../computer_use_engine/protocol/execution.py)

## 哪些代码共享，哪些代码归路线所有

两个桌面共用 SDK 类型和原生协议。维护代码时可按以下边界定位。

- Python 的 `interaction/write/request/pipeline.py` 接收装配好的派发函数。`interaction/write/engine.py` 接入 A 现有的定向选路，`interaction/write/request/isolated.py` 拥有 B 的对象请求转换，`interaction/global_input.py` 拥有显式全局输入。共同的原生调用与回执整理可以保留为一个函数。
- Swift 的 `NativeWritePipeline.swift` 只分派已解码的命令。A 定向写继续使用现有 `Control/Click` 等模块。`NativeGlobalInputUnit.swift` 执行直接全局输入。B 的对象执行入口 `IsolatedTargetInput.swift` 将指针与键盘操作分别交给 [IsolatedPointerInput](../../os_adapter/macos/Sources/Control/IsolatedPointerInput.swift) 和[对象焦点准备](../../os_adapter/macos/Sources/Control/IsolatedKeyboardFocus.swift)。两个执行入口平级，分别调用公共窗口和事件函数。
- 全局鼠标和键盘从握手取得同一个 [NativeDesktopEventEndpoint](../../os_adapter/macos/Sources/Runtime/NativeDesktopEventEndpoint.swift)，提供派发和配对释放所需的能力。B 的绑定校验实现留在 `NativeIsolatedDesktop.swift`。公共窗口、坐标和事件模块只使用自身所需参数，因此可以移除它们对 `IsolatedTargetInput.Scope` 和桌面模式的反向依赖。

| 职责 | 边界及迁移落点 |
| --- | --- |
| 窗口与目标事实 | 共用窗口身份、截图坐标映射、当前几何、原窗口置前与重新取点。B 的键盘接收者、[具名动作映射](../../os_adapter/macos/Sources/Control/IsolatedClickAction.swift)和[对象几何与命中规则](../../os_adapter/macos/Sources/Control/IsolatedObjectGeometry.swift)各自归 B 的对象模块。已有元素身份、菜单展开状态和滚动区域查询按需复用，调用方决定何时需要这些事实。 |
| 对象操作策略 | A 的定向引擎拥有自己的候选、重试条件和前台归还。B 模块拥有目标作用域、置前后的重新定位、当前接收者、手势等价性及 B 内允许的恢复。直接全局模块拥有裸输入和 `windowPoint` 的原合同。新增 B 的等价菜单手势只应改 B 的对象模块及其测试。 |
| 系统输入原语 | 复用 `NativePointerEvents`、键盘编码、`PairedInput`、可复用的选区校验和剪贴板事务。通过参数传入已选坐标、滚动尺寸、派发／释放函数和必要的原位检查。公共事件代码无需理解元素类型、A/B 名称或后台候选优先级。 |
| 全局事件端点 | 驱动握手绑定 A 的 HID 端点或 B 的会话端点。A 的普通启动器显式隔离 B 的私有启动参数。B 将已验证的 UID、图形安全会话和驱动代次绑定到本连接，沿用现有会话有效性检查。在真实 `post` 紧前检查，包括诊断采样之后和补发释放之前。B 的激活辅助进程及剪贴板写入同样在产生副作用处验证其会话。 |
| 预算、取消与回执 | 同一公开调用的准备、输入与恢复共用总预算。每次原生操作固定其目标和意图。关窗时若首次尝试可证无副作用、清理完整，沿用既有规则，在原窗口重新解析已更换的关闭控件并合并两次尝试记录。由执行路线提供“动作已满足且零派发”等事实，公共回执据此处理，移除对 `isolatedTarget` 字段的推断。分别记录准备、已提交事件、部分效果和清理状态，写后观察有独立结果。[关窗恢复](../../computer_use_engine/interaction/write/request/window_close.py) |

所需的共享接口很小。鼠标序列消费“起点、终点、页长、派发前检查、写事件、释放事件”。能满足这些合同的现有函数直接复用。A 的键鼠定向机制继续传窗口或进程派发函数。显式全局和 B 对象传各自已绑定的全局端点。端点负责“这个事件现在还能否投递到这里”。对象模块负责“现在是否仍该对这个对象做这件事”。[窗口准备](../../os_adapter/macos/Sources/Control/NativeGlobalClickTarget.swift) · [指针序列](../../os_adapter/macos/Sources/Control/NativePointerUnit.swift) · [配对释放](../../os_adapter/macos/Sources/Control/PairedInput.swift) · [当前 B 会话核验](../../os_adapter/macos/Sources/Runtime/NativeIsolatedDesktop.swift)

## 用具体操作检验模块边界

**以 B 的 `element.click()` 为例。** Python 保留原窗口、元素引用和预算。B 驱动解析原绑定，按需置前原窗口。准备可能改变几何，因此在同一次原生操作内重新取点，紧邻按下复核原元素身份及可命中的位置，然后由会话端点派发。绑定元素可复用现有身份校验，以可取得的身份变化识别被回收的表格单元格。值、选区、普通重排和暂缺可选属性分别遵循已有身份合同。点击截图像素时只依赖截图和原窗口的有效映射，裸坐标只依赖本次桌面输入。三者不用承担相同的 AX 前置条件。[元素身份](../../os_adapter/macos/Sources/Objects/ElementIdentity.swift) · [原对象读取与复核](../../os_adapter/macos/Sources/Read/NativeApplicationReader.swift)

| 用例 | 设计要求与验收依据 |
| --- | --- |
| 一页滚动 | 初版在小窗口和内层列表上也取显示器尺寸。分别由窗口路线传窗口尺寸、元素路线传其滚动区域或有证据的可见尺寸、直接全局路线传原有显示器尺寸。三者复用同一滚轮编码。在同屏的小窗口和内层列表验证接收者与滚动量。[窗口尺寸](../../os_adapter/macos/Sources/Control/NativePointerUnit.swift) · [元素页长](../../os_adapter/macos/Sources/Control/NativeElementPointerUnit.swift) |
| 绑定拖动 | 按当前合同解析两个端点。App 内拖动按原物理窗口核对归属，准备后刷新起止点。持键期间若原窗口移动或消失，在原手势的预算内处理新几何或安全结束，保留已按下的事实。拖动产生的正常浮层本身不足以判断失效。裸 `Computer.drag` 仍允许跨窗。 |
| 聚焦、按键与替换 | 裸按键发给当前焦点。B 的 App、窗口、容器和编辑器分别按其调用作用域准备接收者。即将开始新的按键时核对必要的接收关系。已聚焦的 `focus()` 可以零派发。全文替换复用已有选区与接收者校验，粘贴复用剪贴板所有权与恢复。用同名窗口和兄弟编辑器检验错写。[替换机制](../../os_adapter/macos/Sources/Control/NativeReplacementUnit.swift) |
| 菜单与关闭 | `open_menu()` 核对原菜单是否已经展开，已满足则零次点击。具名动作仅映射为有证据的等价手势。关闭窗口的手势只作用于已绑定原窗的关闭控件。普通 `click()` 按调用者的鼠标按钮和单击／双击参数派发。[已有菜单状态判断](../../os_adapter/macos/Sources/Control/NativeMenuUnit.swift) |
| 取消、断线与重连 | 首个事件在实际提交前被确定拒绝时，回执记录零输入及已发生的准备。按下后只向同一有效端点完成必要释放。会话已失效时标明部分派发或清理未知。丢失回执时按原不确定性报告。新连接使旧 B 引用失效，A 的引用仍可用。 |

**网页手势和写后观察各有证据。** Chrome 的页面可以已经处理真实鼠标事件，而同步无障碍树仍显示旧状态。B 的 `open_menu()` 在确认原菜单前可做一次只读的命中查询，再检查原 opener 的展开状态。普通点击或拖动完整释放后，B 只给原进程、原窗口登记最后释放的位置。读取该窗口时，驱动可以让已识别的 Chromium 页面更新无障碍数据，随后仍从原窗口采集。一次成功查询由自动写后观察和随后的显式读取共用。接收手势的事实与读取到的内容分别记录。[菜单确认](../../os_adapter/macos/Sources/Control/IsolatedTargetInput.swift) · [窗口读取](../../os_adapter/macos/Sources/Read/NativeChromiumWindowRead.swift) · [读取回归](../../os_adapter/macos/Tests/IsolatedWindowReadTests.swift)

## 宿主只传递桌面归属

Agent 按可编辑提示词选择桌面，SDK 以实际句柄的控制器为准。MCP 将这个来源随观察、图像、回执和预览目标保存到各自的生命周期。并发写后观察以“来源和操作”关联。B 退役使旧引用失效，已交付快照保留历史来源。读取 B 而 B 无可用实时预览时，停止显示上一个 A 窗口。双桌面下的错误恢复提示也使用原请求所属的 Computer。[MCP 宿主](../../interface_adapter/mcp/runtime.py)

双桌面启用 `pause_on_user_input` 时，MCP 只把 A 驱动实际提交的全局键鼠事件计为自身活动。逐个事件的派发时间用于匹配 A 的空闲探针，因此执行空文本输入或调用完成后的观察期间，用户的键鼠活动仍会触发暂停。[暂停判断](../../interface_adapter/mcp/desktop_activity.py) · [回归场景](../../tests/regression/mcp/test_shared_desktop_pause.py)

参考 Agent 的 `route_task` 在选择并执行已注册 GUI 模板前取得目标桌面。原有写死 `computer` 的模板归 A，可复用模板通过传入的 Computer 运行，写后验证沿用同一绑定。B 没有合格模板时返回在 B 上直接操作的现有 GUI 流程。可确定只访问 B 的任务跳过 A 的键鼠活动等待。混用两个句柄的自由脚本若要按实际 A 操作暂停，须保留此前 B 的结果，并让宿主监督器识别等待，独立于原生输入预算。宿主层的修改可以用模拟驱动单独交付。[参考 Agent 工具](../../computer_use_agent/toolkit.py) · [路由执行](../../computer_use_agent/routing/router.py)

## 迁移步骤与验收标准

1. **固定三条路线的基线。** 用同一组公开调用记录选中路线、原生报文、目标、准备、按下／释放、结果及写后观察。覆盖仅启用 A、同时启用 A/B、B 启动失败，以及把另一桌面的绑定传入当前调用。用同一测试环境和基线修订对照既有失败。
2. **先做等价拆分。** 在 Python 会话装配处注入对象写入函数，在 Swift 写入入口分别调用直接全局与 B 对象执行。移动现有逻辑，保留公开签名和线上编码。完成一步即删除该步原有的条件分支与重复实现。在此阶段以当前行为作对照，已确认的缺陷另写期望行为的回归用例。
3. **收拢传输与清理。** 在握手时绑定端点，令鼠标、键盘和配对释放使用同一端点，并保留副作用紧前核验。用可控时点分别触发首个按下前、按下后、释放时的取消和失联，核对真实派发计数与回执。独立验证 A 的定向点击和显式 HID 点击。
4. **在所属模块修语义差异。** 先给元素复用和小窗口滚动建立失败用例，再在 B 对象模块修正。用相邻成功场景约束误拒绝，例如同一记录合法移动、截图点缺少 AX 元素。菜单、拖动和编辑接收者按同样方式逐项验收。宿主归属问题可并行处理。
5. **从用户侧复验。** 对 A/B 分别运行同一编辑器点击、替换和保存脚本。再测窗口与桌面截图点、浏览器菜单和拖放、B 重启，以及 A 实体键入期间 B 的前台操作。记录每桌面实际接收次数、一次调用成功、额外补救、A 焦点／光标／剪贴板与耗时。独立桌面初版的实机记录用于对照，迁移后的结构独立测量。

现有自动化入口可从以下三组开始，首组覆盖旧 SDK 边界，第二组覆盖双桌面，第三组覆盖 macOS 原生实现。新增问题需有能在修复前失败的最小用例。Python 环境按仓库的[回归测试说明](../../tests/regression/README.md)准备，真机流程见[单 Mac 双桌面指南](../macos-agent-desktop.md)。

```sh
uv run --no-sync pytest tests/regression/test_pipeline_scope_contract.py tests/regression/compatibility/test_public_sync_sdk.py tests/unit_tests/test_write_execution_boundaries.py
uv run --no-sync pytest tests/unit_tests/test_isolated_*.py tests/regression/test_isolated_*.py tests/regression/mcp/test_optional_agent_computer.py
swift test --package-path os_adapter/macos
```

## 维护时从哪里改

| 需求 | 主要修改位置 | 应一起核对的行为 |
| --- | --- | --- |
| 某个控件在 A 上支持更可靠的后台点击 | A 的定向点击机制与其候选条件 | 已有后台点击、必要激活与前台归还。[定向点击](../../os_adapter/macos/Sources/Control/Click) |
| B 上的 `open_menu()` 需要识别一种等价的前台手势 | B 的动作映射及菜单状态判断 | 原菜单已展开时零派发，普通 `click()` 保留按钮和次数。[B 动作映射](../../os_adapter/macos/Sources/Control/IsolatedClickAction.swift) · [原生回归](../../os_adapter/macos/Tests/IsolatedTargetInputTests.swift) |
| 调整鼠标或按键的释放时机 | 共用的事件序列及配对释放 | 分别验证按下前拒绝、取消后释放和 B 会话失效时的派发计数。[配对释放](../../os_adapter/macos/Sources/Control/PairedInput.swift) · [端点测试](../../os_adapter/macos/Tests/NativeIsolatedDesktopTests.swift) |

可以从同一条 `element.click()` 的追踪判断修改落在哪一层。A 显示 `DirectedObjectWrite` 和实际选中的定向机制。B 显示 `IsolatedObjectWrite`，驱动只对该会话提交前台手势。直接调用 `computer.click(...)` 或 `agent_computer.click(...)` 则从显式全局入口开始。[对象路线回归](../../tests/regression/test_isolated_object_input.py)

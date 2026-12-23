# Windows 定向输入、队列状态与交还

Windows 的 `App` 和 `Element` 可以在另一个窗口遮住原窗口时操作有定向能力的控件。用户可以继续在前台窗口打字。调用方仍使用同一套同步接口。只有显式 `Computer` 输入会走全局键鼠路线，开启全局权限不会扩大对象操作的范围。

**能力边界**　SDK 对接收窗口投递输入，跟踪应用自己改变的捕获与焦点。在已核实的非前台队列中，可以让应用同步读到按下的键和按钮。系统指针、全局命中测试、异步键态等仍反映用户桌面。应用也有可能自行激活或移动指针。不能将此能力视为每个应用都有一套独立的完整 Windows 桌面。

- SDK 不安装常驻服务或过滤驱动，不向目标进程装入代码，不修改应用文件、启动参数或框架事件处理。支持绑定已运行窗口。
- 使用标准窗口、输入队列和无障碍接口。需要能访问原交互桌面、目标窗口与相应的提供程序。保护桌面、权限、应用实现和目标自身的生命周期仍会限制可用性。
- 应用内部负责控件命中、事件路由、快捷键处理和编辑结果。驱动检查承载这些操作的窗口、控件、接收线程和输入机制。没有可用路线时，调用方根据回执和实际效果决定是否使用全局输入。

## 一次调用的执行路径

```text
App / Element
  │  带 surface 的绑定、意图、原有截止时间
  ▼
Python transport ── begin 能力协商 ── Windows 常驻驱动（本次连接）
                                       │
                         ┌─────────────┴─────────────────┐
                         ▼                               ▼
                 可替换的 UIA 工作进程               原连接持有的拖动会话
                 观察、绑定、选择路线                 手势编号、期限、位置
                    │            │                        │
             语义动作或正文    成对输入请求 ── 原窗口校验 ─┘
                    │                         │
                    │                         ▼
                    │                独立输入进程，唯一发送者
                    │                ├─ 发送线程，定向消息
                    │                └─ 临时线程，局部捕获和同步键态
                    ▼                         ▼
               原窗口、控件和应用输入队列 ── 应用自行处理
                                       │
                         派发事实、清理结果、桌面影响
```

1. [传输层](../computer_use_engine/native/transport.py)沿用 `begin → inputContext → execute → finish`。由 [Windows 驱动](../os_adapter/windows/Sources/Runtime/NativeWriteOperation.cs)根据已绑定的窗口和本次机制按需建立定向输入会话，管理虚拟键态及其有效期。读取、启动和显式全局输入不进入定向会话。
2. [NativeRuntime](../os_adapter/windows/Sources/Runtime/NativeRuntime.cs) 在解析操作前开始观察前台归属。原应用、原窗口和元素的身份与实时几何、焦点、捕获分开维护。历史接收者只用于补充空缺，不能压过新出现的有效焦点。局部路线不适用时仍可评估同一次调用内其他合格路线。
3. [NativeIsolatedRuntime](../os_adapter/windows/Sources/Runtime/NativeIsolatedRuntime.cs) 校验工作进程提交的窗口与常驻驱动保存的身份。各进程独立追踪窗口代次，不跨进程比较局部计数。分段拖动由原连接持有，不能换连接继续使用。读取进程可以在已交付图像后要求更换。驱动先保存窗口和截图绑定，核实旧进程退出，再按需创建新进程。
4. 对需要配对的动作，[DirectedInputChannel](../os_adapter/windows/Sources/Runtime/Directed/DirectedInputChannel.cs) 按需启动同一驱动可执行文件的输入进程。默认输入进程是常驻驱动的子进程。若上层程序已提供独立输入进程，则通过本地专用管道连接它。两者使用同一套输入命令和交还逻辑。[DirectedInputHost](../os_adapter/windows/Sources/Runtime/Directed/DirectedInputHost.cs) 负责唯一一份活动配对。UIA 工作进程退出时，输入进程仍能处理取消。普通控件动作及文本不要求创建鼠标配对。输入进程按需建立[窗口局部激活](../os_adapter/windows/Sources/Control/Directed/DirectedActivation.cs)，每次操作结束即释放本次的输入预留，默认保留窗口的局部激活状态。[临时剪贴板](../os_adapter/windows/Sources/Control/Directed/DirectedClipboard.cs)和[原生菜单](../os_adapter/windows/Sources/Control/Directed/DirectedMenu.cs)也由独立进程持有结束与清理责任。
5. [DirectedPair](../os_adapter/windows/Sources/Control/Directed/DirectedPair.cs) 区分预留、可选准备、按下、移动、松开或取消。预留不发送输入。准备可能改变局部焦点或悬停。进入按下前向常驻驱动交接清理所需的最少信息。只有已绑定的目标可以收消息。松开是否送达无法确定时不会重放。
6. SDK 分开返回准备、派发、已确认进度、清理和桌面影响。用户可以继续观察目标，判断是否真的点中、改字或滚动。[回执与使用方式](mcp.md#后台输入与回执)给出了字段的含义。

### 路线不可用时如何继续

[公开操作清单](../tests/regression/windows_fixtures/dispatch_matrix.md)列出各操作的原始目标和独立机制。Windows 通过 `nativeWindowCatalogue`、`nativeDirectedFallbackV1` 和 `nativeDispatchEvidenceV1` 分别声明窗口目录、原地址检查和派发证据。原地址检查只协商能否发送 `inputContext.minimum`。可选的派发明细不影响候选、顺序或恢复。未提供专用检查的端口，在仅查过临时接收者时仍能用普通查询核实原绑定。

[写入流程](../computer_use_engine/interaction/write/pipeline.py)保留调用原意、限定窗口、具体元素或截图引用，用同一个调用期限处理准备、执行和清理。出现局部解析失败、空候选或某个机制确定没有提交时，[决策步骤](../computer_use_engine/interaction/write/passes/write_replan_gate.py)结合已尝试的路线继续处理。相同机制换了候选 ID 也不能重新发送。用户接管、取消或已知原对象销毁时停止新增输入。

例如，按钮没有可读边界时，仍可使用同一对象的 Invoke。只有点位可用时，仍可向原接收者发鼠标消息。短时调用会为直接派发留出时间，直接地址不可用时仍可检查独立对象方法。右键、双击和强制指针不能降成 Invoke。准备失败与输入进入目标后未返回分别记录，后者不能靠重复执行来确认效果。

首次连接时，等待发送进程就绪与首次预留共用原来的 5.5 秒上限，仍受本次调用期限约束。单次键鼠输入的 4 秒配对时间从发送进程接受预留开始计算。预留本身不会发送输入。没有待释放的手势、菜单或操作时，若预留失败，关闭空闲连接后可以继续评估其他路线。已经进入发送阶段的动作仍保留原有的进度与配对清理。

对系统菜单，`open_menu()`、普通点击和按键可连续使用。快捷键或另一会话先打开菜单时，驱动从当前弹窗、所有者线程、菜单句柄和项位置确认接收者。已打开的菜单不必再次激活。原编辑框仍有插入点时，发往应用的导航键由当前菜单循环处理。结束本次按键配对时保留菜单，菜单关闭后应用自行决定下一个接收者。驱动不直接构造命令 ID 执行业务。

查看 `impact["decisions"]` 可以追踪停止阶段、原地址类型、预期机制与尚未解释的缺口。每条证据只解释对应的机制。

| 回执字段 | 已查明的事实 | 对其他输入的影响 |
|---|---|---|
| `address_issue = otherControl` | 检查的点位命中另一控件 | 原对象的等价动作仍可独立尝试 |
| `address_issue = sharedReceiver` | 原元素共用窗口，当前键盘接收者无法指向它 | 其他可寻址的对象操作保持可用 |
| `selection_issue = ancestorWindow` | 元素借用了祖先窗口，无法按独立 Edit 控件插入 | 仍可恢复原控件的本地焦点或使用按键 |
| `address_issue = noMenuSurface` | 已收起的子菜单项和父菜单均无可指向的区域，且原对象没有可用命令 | 仅解释这次旧菜单项的零派发，其他菜单仍可使用 |

读取失败本身无法证明上述冲突。短时调用优先检查原地址时，如果该路线明确没有提交，剩余时间仍会用于检查其他机制。工具结果还会保留已提交的前缀和清理事实。写后读取失败不会撤销已经发生的写入。

每次输入的 `attempts[].cleanup` 保留原生执行当时的清理结果。写后观察结束时，前台恢复情况由 `actual.foreground_restoration` 表示。如果这一步无法确认，错误和操作事件还会单列 `scope_cleanup = unknown`。即使两处清理结果不同，已经派发的动作也不应重发。

### 已运行应用的绑定

在 Windows 上，`computer.app(selector).element("名称")` 可以直接查询运行中的应用。首次调用先协商平台，再查询该实例的窗口和可用控件根，逐窗核对实际匹配。多个控件同名时可以用路径或 `window=` 明确目标。数字引用只指向曾经返回的对象。首次调用 `app.reopen()` 也会让原生驱动检查窗口是否已经最小化。

窗口目录和截图可以在 UIA 首次读取超时时返回。如果只交付了一个可以确认身份的窗口，随后按名称或路径查找元素时，SDK 会在本次查询的预算内补取该窗口的 UIA 根。新取得的焦点、同名窗口或旧数字引用都不能代替这个窗口。单独补取查询根不会改变默认键盘目标、截图坐标或已交付的控件树。

部分受限窗口允许读取进程名，却不允许读取启动时间。过去一处缺失会使整个进程名目录不可用。[Win32 目录](../os_adapter/windows/Sources/Objects/NativeStore.cs)现在在能核实窗口与进程对应关系时保留这个名称，并明确标记应用身份缺失。[应用匹配](../computer_use_engine/native/query/directory.py)可以用它排除不相关的名称，不能仅凭它选择进程。同名冲突、应用标识与启动项解析仍保留相应的不确定性。这项处理不扩大输入权限。

### 一次配对操作如何结束

下图描述[驱动的私有配对协议](../os_adapter/windows/Sources/Control/Directed/DirectedInputClient.cs)。调用方无需直接管理这些状态。文字、控件主动作和一次滚轮消息各自保留原本的派发语义。滚轮可复用鼠标准备，但没有与它配对的松开。

```mermaid
stateDiagram-v2
    [*] --> Reserved: reserve 核对原窗口
    Reserved --> Prepared: prepare 需要局部捕获
    Reserved --> Entering: press
    Prepared --> Entering: press
    Entering --> Pressed: 按下调用返回
    Pressed --> Pressed: move 复查捕获与坐标
    Pressed --> Releasing: up
    Releasing --> Finished: 松开调用返回
    Releasing --> Uncertain: 超时或连接中断
    Reserved --> Cancelling: 取消
    Prepared --> Cancelling: 准备失败或接管
    Entering --> Cancelling: 按下结果不明
    Pressed --> Cancelling: 接管或异常退出
    Cancelling --> Finished: 本次借用的状态已清理
    Cancelling --> Uncertain: 清理无法确认
    Finished --> [*]
    Uncertain --> [*]
```

- 进入按下前，输入进程先将本次配对编号和是否设置了队列高位回报给常驻驱动。这个信号只划定失联后的清理责任。它不能证明消息已发出。
- 正常松开与取消走不同的结束路径。确认取消后，已经可能产生的业务效果仍保留。松开结果不明时可以清理仍可证明归属的捕获，不能推导出还应再发一次松开。
- 持按跨越多个调用。[原连接的手势状态](../os_adapter/windows/Sources/Control/NativeDragSession.cs)记录位置、原截止时间、结束原因和松开派发情况。观察和状态查询不续期。若清理无法确认，旧句柄不能继续移动或迁移到新连接。
- 后台按下已经送达，应用却从未取得捕获时，接管瞬间的空捕获无法证明旧手势已取消。应用可能仍在处理激活通知。此时停止发送并保留 `unknown` 和 `releaseDispatch="notDispatched"`，避免给用户的新交互补发松开或取消。已观察到原捕获正常结束和正常请求松开的情形分别处理。

## 投递与反向查询

**只要仍能向原目标派发，就尝试派发。** 对 App 和 Element，优先选用合适的后台机制。机制缺失、可选查询失败、无法预测应用是否响应，均不足以拒绝操作。最后一条定向路线按 Agent 的指令发送，由应用决定如何处理。App 可以在未报告子焦点时使用它自己的窗口。Element 仍绑定原对象，共享窗口已把输入交给另一对象时，不得向该对象误投。

窗口已经关闭、元素已经销毁、用户已接管、必要的输入通道已失效等情况要如实报告。一次动作可能已执行后，保留派发事实和清理结果，不因读不到变化就重发。只有调用方显式使用 `Computer` 的全局输入方法，才会向系统当前桌面派发。

| 能力 | 驱动实际做的事 | 仍须验证的边界 |
| --- | --- | --- |
| 截图点、元素点击 | 普通左键可使用等价的控件主动作。按整窗命中区分客户区、菜单栏和边框。客户区使用 [MapWindowPoints](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-mapwindowpoints) 转换单点，非客户区保留屏幕坐标和命中代码 | 右键、双击和 `force_pointer=True` 保留指定按钮及次数。应用可自行忽略消息 |
| 拖动与捕获变更 | 每次移动和松开前用 [GetGUIThreadInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguithreadinfo) 读取目标线程的实际捕获，在同一根窗口、进程和接收线程内重新换算坐标。未观察到捕获时保持定向拖动的原接收者。观察到捕获且随后释放时，只在原窗口内重新命中 | 跨线程或弹窗转移没有可验证的原绑定时停止。已有菜单、移动调整或捕获不能被新按下覆盖 |
| 滚动 | 先使用可核实的视口能力。窗口消息的滚轮坐标采用屏幕坐标，长滚动分段检查接管 | 共享表面可用局部捕获投递横向和纵向滚轮。控件可能忽略滚轮或改变实际滚动距离 |
| 文字、按键与修饰键 | 复核窗口局部焦点、真实编辑器及文档。单键按下和松开由同一所有者处理。组合键可在原窗口的独立后台队列中投递，带有 Shift、Ctrl、Alt 和 Win 的同步状态 | 排队消息的处理时刻由应用决定。不能用短暂的同步键态模拟所有组合键。输入法合成、系统快捷键和应用自定义绑定不能一概保证 |
| 整段替换 | 先用控件自身的选区协议。无可用范围或无法确认时，向同一接收者派发 Ctrl+A，再发送正文或清空命令 | 选区和正文分开记录。应用可重映射 Ctrl+A 或再次修改选区，需核对实际文本 |
| 粘贴 | 支持 `WM_PASTE`、定向 Ctrl+V 和从原窗口菜单核实的粘贴命令。发出后不根据文本是否可见改发第二遍 | 剪贴板仍为系统共享。其他读者可能看到临时内容，用户的新复制优先 |
| 菜单 | 检查原窗口的菜单、路径与当前展开层级，向原队列发送菜单导航 | 避开会生成桌面按键的代理。系统弹出窗口在调整层级前可能短暂遮挡前台 |

[DirectedQueueState](../os_adapter/windows/Sources/Control/Directed/DirectedQueueState.cs) 在 SDK 自己的无窗口线程上短时关联非前台输入队列。先检查活跃窗口、线程、捕获、物理按键和冲突，成功后再读当前键表。只调整本次操作涉及的高位。[同步状态投影](../os_adapter/windows/Sources/Control/VirtualInput/QueueModifiers.cs)按本次操作设置 Shift、Ctrl、Alt 和 Win，清除不需要的修饰位。前三种修饰键同时置通用位和左键位，Win 使用左键位。清掉对应右键高位，保留切换位和无关键位。无修饰点击、移动和滚轮需要中性修饰状态。不会释放用户在前台按住的键。松开前先清主键，完成后再清借用的修饰位并解除关联。不会恢复一份过期的整表快照。原生编辑框已有非空选区时，设置鼠标高位可能导致按下等待真实拖动，因此该路径只使用定向消息携带的按钮掩码。

鼠标消息及同步键表使用逻辑按钮。[异步按键查询](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getasynckeystate)使用物理按钮。定向路线在每次读取左右键的物理高位时按 `SM_SWAPBUTTON` 换算，保持同步键表、消息类型和坐标原样。SDK 不修改系统设置。中键和键盘按键无须换算。

前台在另一个窗口按住同一鼠标键时，只有确认该窗口持有独立的鼠标捕获，驱动才能把它与这次后台点击或拖动分开。物理按下有时先于前台取得捕获，驱动在归属不明时短暂等待捕获开始，再读取前台、捕获和按键状态。若目标需要先收到移动消息，驱动在移动前和移动后分别核对。准备中传来的前台按下位只能在原有非前台队列仍然独立、已有的局部捕获仍属原窗口时清除。

前台随后松开，后台借用的同步按下位也可能丢失。实机曾在同一条移动消息中先读到键表左键仍按下，再读到单键已松开。对已借用该位的点击和拖动，在首次按下和每条移动的接收者确定后，派发前由关联线程调用 [GetKeyState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getkeystate)。发现失去按下位后再读最新键表，复核队列隔离并仅修补本次按钮。等待计入原命令预算，期间不补发鼠标事件。

前台松手也可能发生在目标处理按下消息的过程中。如果此时前台正单独捕获同一按键，首次按下前给它一个短暂的松手机会，最多等待剩余命令预算的四分之一，计划上限 80 毫秒。没有前台按住时不等待。之后重新检查目标和按下位，允许长时间持按的两条交互继续并行。[前台窗口结束捕获的通知](https://learn.microsoft.com/en-us/windows/win32/winauto/event-constants)会唤醒正在维持按钮状态的关联线程，触发一次同样的核对。这个通知独立于下一步派发，不确认任何发送。等待期间不轮询按键。通知可能迟到，应用仍可能短暂读到松开。该处理不能原子隔离物理按键的变化，也不改变应用收到的异步物理状态。

这里利用了 [AttachThreadInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-attachthreadinput)、[GetKeyboardState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getkeyboardstate) 和 [SetKeyboardState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setkeyboardstate) 的队列行为。Windows 会在关联变化时重置键态。驱动不关联用户的前台队列，关联结果也不等于持久状态隔离。发送线程与临时线程分开，因为相同队列时 [SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw) 可能无法按给定超时返回。

### 应用自定义组合键

Windows 分别读取每个 HWND。应用目录完整且只有一个原生窗口时，即便系统未报告焦点，交付给调用方的该窗口元素树或窗口截图也能为后续 App 按键确定目标。窗口、表面和实例必须与目录吻合。桌面截图不能提供这项绑定。此规则不推断系统焦点，不提前提交同一脚本中尚未交付的观察，也不从不完整目录或多个窗口中猜测目标。

`press_key` 使用 SDK 现有键名。窗口公开的唯一快捷键绑定和编辑器命令可以提供快捷路径。未发现匹配、命令不可用或菜单尚未展开时，[键盘驱动](../os_adapter/windows/Sources/Control/Keyboard/NativeWindowKeyboard.cs)仍可同步投递组合键。App 优先使用原窗口的局部接收者，缺少子控件焦点记录时也可交给原窗口处理。Element 不会被改投到父窗口。

在前台记事本的实测中，窗口接收了修饰键消息，但文件没有写入。部分 XAML 和 WPF 菜单只在展开后公开快捷键。[驱动](../os_adapter/windows/Sources/Control/NativeWindowCommands.cs)在执行前台 App 的 Ctrl 或 Alt 组合键时，若尚未发现公开绑定，可在原调用预算内依次展开当前窗口的顶层菜单。查找会短暂显示菜单，只适用于可打印主键和功能键，跳过系统键、普通输入、方向键、标签切换以及已经展开的菜单。后台窗口不为此置前。

查找依据是菜单层级和控件公开的 `AcceleratorKey`，不依赖应用、菜单名称、标识或位置。调用前再次核对窗口归属、对象身份、可用状态和 `Invoke`。同一对象在窗口和弹窗中的重复记录可合并，多个不同对象同时匹配时不猜选。未匹配时先收起本次展开的菜单，再尝试下一项或原定向按键路线。

菜单展开与状态读取属于准备步骤。若 UIA 提供程序超时或菜单项失效，驱动保留展开的实际回执，清理本次打开的菜单，并重新核验原键盘接收者后再投递按键。请求已取消、超出总时限、用户接管、原窗口失效或清理失败时停止。已进入调用的命令不会重发。

可在专用 Windows 测试桌面运行 `python tests/manual/windows_background_matrix.py <独立输出目录> wpf-lazy-menu --quiet`。该用例使用临时 WPF 应用，核对跨菜单命令的实际执行次数、冲突绑定、导航键和预先展开的菜单。记事本的 `notepad-save` 用例另行检查磁盘文件内容。

菜单在派发前消失、只读的命令查询未获答复时，驱动仍可重新核实原接收者并发送按键。若已经开始调用命令，即使返回错误，也不会补发。窗口在准备中确认接收局部焦点通知后，无须再提供标准文本框才能接收 App 按键。键盘布局没有翻译出独立字符时，仍发送按下与释放，省略字符消息。

同一 Scintilla 视图可由多个标签共享。标签数量不能代表文档发生改变。驱动在检查、执行和逐次投递前核对编辑器报告的文档标识，发现改变时停止。只读、禁用和缺少可写属性会影响对应编辑方法的选择。仍能定位原接收者时，字符和按键投递由应用自行处理。

驱动把主键按下和释放发往同一接收者，保持修饰状态直到主键释放。含 Alt 且不含 Ctrl 的组合使用 [WM_SYSKEYDOWN](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-syskeydown) 和 [WM_SYSKEYUP](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-syskeyup)。`Ctrl+N` 不追加字母 n。应用仍可忽略按键或自行处理，调用方可在收到 `dispatched` 后读取窗口确认。无法隔离修饰状态时，驱动不会只发主键，也不会自动调用全局输入。

`app.press_key("ctrl+v")` 可由窗口自定义处理，无须先确认焦点处有可写文本框。`paste(text)` 携带具体内容，仍须检查接收者和临时剪贴板。

### 前台输入与队列切换

在中文输入环境的实机测试中，关联或分离两个后台线程也可能使无关前台编辑框漏收按键。编辑框仍有焦点，最终字符数也可能正确。驱动在这两种切换前读取会话的[最近输入时间](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)，不读取前台按键内容。同一系统时钟刻度可以包含多次输入。最近仍有活动时，驱动让当前刻度结束，短暂等待并重新采样。目标的有效性和前台归属在等待后复核。按钮、修饰键和应当释放的捕获先清理，再等待分离。

这一步只在需要改变队列关联时执行。空闲时直接继续。持续输入可能增加操作与交还时间。观察循环的预算为每次切换 76 毫秒，计时器与线程实际唤醒可能更晚。缺少[高精度计时器](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)时只能使用普通调度精度，实测保护效果较弱。输入时间可能回退，也不能证明按键已被应用消费。程序自己的输入法、物理键盘和其他 Windows 版本仍需独立验证。

### 应用主动查询

| 应用主动查询 | 在这条路线中读到什么 |
| --- | --- |
| `GetKeyState`、`GetKeyboardState` | 成功借用的同步高位，可与收到的按下、移动、松开配对。队列中异步处理的消息不能假定仍与借用期重合 |
| 捕获与焦点 | 实际队列状态。应用改变接收者后按当前状态处理 |
| [GetCursorPos](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getcursorpos)、[WindowFromPoint](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-windowfrompoint) | 真实系统指针和桌面命中，可能是遮挡窗口 |
| [GetAsyncKeyState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getasynckeystate) | 系统异步键态，不能用同步键表替代 |
| [GetMessagePos](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getmessagepos) | 接收线程最近取出的消息位置。定向发送前可投放本步位置。消息循环尚未取出或已取出其他消息时，读数可能不同 |
| [GetClipCursor](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getclipcursor) | 系统指针的实际活动边界。定向输入回执的 `desktop_changes.cursor_clip` 记录采样发现的变化，驱动不强制写回旧边界 |

[位置准备](../os_adapter/windows/Sources/Control/Directed/DirectedMessagePoint.cs)在适用的后台定向路线中，按照实际接收窗口的 DPI 和当前屏幕点，向它的线程发送无窗口句柄的 [WM_MOUSEMOVE](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-mousemove)。接收线程的消息过滤器可以观察到这条准备消息。点击、移动、滚轮仍通过原有窗口消息投放，准备不补发按钮。捕获转移后按实际接收者重新计算。

`impact.attempts[].actual.effects` 中的 `PostThreadMessageW(WM_MOUSEMOVE)` 为准备阶段的记录。`invoked` 表示已投递至少一次，`possible` 表示无法确认。两者都没有证明接收线程取出或读取了位置。计时器等后续消息可以替换它。辅助等待与原操作共享时间预算，等待之后仍要复核目标。调用方应根据实际业务状态判断结果，不能因读数不明重复执行点击。

原线程在准备期间可能取得新捕获。驱动在位置标记入队前检查本步是否仍属于旧操作，在发送窗口消息前再次复核。即使按下被拒绝，也要区分三份事实。请求的按下可以是 `notDispatched`，位置标记可能已经发出，取消预留的 `DirectedInput.Cancel` 也可能已经执行。不要用最外层的 `effect` 反推是否点过。

### 实验性窗口队列投递

在启动 SDK 客户端前设置环境变量 `COMPUTER_USE_WINDOWS_QUEUED_POINTER=1`。只需配置客户端，运行中的目标应用无需安装组件、注册或重启。关闭客户端并清除该变量后，新连接使用原路线。实验不改变 `Computer` 的全局输入语义。

该选项适用于接收者就是后台原窗口、没有子窗口、无需预先取得局部捕获的左键单击和拖动。资格在按下前确定。其他候选继续使用各自的投递方式。SDK 不根据应用名或 UI 框架选择该选项。

- 请求的按下和松开使用 [PostMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-postmessagew)。拖动过程仍向已绑定的接收者发送移动消息。只有实际发过移动的拖动才在松开前通过 [SendNotifyMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendnotifymessagew) 通知终点，按钮掩码为零。原地松开和单击都省去这一步及对应的位置标记。回执按本步调用的机制记录，入队仅能证明派发。
- 按下入队前，接收者须在本次命令的剩余预算内响应。明确拒绝按下时只清理准备状态，不给应用发送取消消息。已经接受按下、随后拒绝松开时，仍要取消原手势。已入队的事件无法由发送者撤回，后续超时保留不确定性。
- 目标窗口可以自己决定是否捕获鼠标。观察到捕获后才有原捕获的释放可供验证。消息循环响应、取得或释放捕获均不能代替应用效果检查。窗口失去响应、用户接管或失去回执时，不自动重按或追加一次松开。
- 在[Windows 实机查询测试](../tests/manual/windows_reverse_queries.py)中，入队按钮的客户区坐标正确，`GetMessagePos` 却读到了客户区数值，和预期的屏幕点有偏移。应用直接读取的 `GetCursorPos`、`WindowFromPoint` 及异步按钮状态仍由系统决定。仅在依赖队列消费顺序、能够核对业务结果的场景试用。无法保证强制中断后应用内部手势已经取消。

前台鼠标位置和前台收到的移动通知要分开检查。Windows 实机上，后台输入期间前台编辑框收到过坐标不变的 `WM_MOUSEMOVE`。若应用按每条移动通知重置悬停计时，仍可能感知到活动。仅比较调用前后的坐标不能验证悬停是否受影响。

即使用户的指针没动，目标也可能自行限制它的活动范围。回执分别保留指针位置、边界、前台、焦点与捕获的观察。采样间发生后又消失的变化可能漏检。不能据此判断每一次系统 API 调用或识别全部变化的来源。

**为什么不能直接切换虚拟桌面。** 任务视图的 [IVirtualDesktopManager](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ivirtualdesktopmanager) 管理窗口分组，没有提供按应用设置全局输入读数的接口。在同一交互窗口站中，同一时刻只有一个 [Win32 输入桌面](https://learn.microsoft.com/en-us/windows/win32/winstation/desktops)处于活动状态。[SetThreadDesktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setthreaddesktop) 作用于调用线程，线程已经拥有窗口时不能直接改绑到其他桌面。[设置系统光标](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcursorpos)会移动共享指针。先移过去再移回仍会干扰用户，驱动没有使用这种做法。允许在独立会话中启动应用的任务，可以参考 [MCP 文档](mcp.md)第 5 节的独立桌面模式。它无法直接迁移原窗口。

另外，Windows 的 [CreateSyntheticPointerDevice](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-createsyntheticpointerdevice) 提供触摸和笔设备模式。[SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput) 把事件加入系统输入流。这两项接口均不提供为指定 HWND 设置独立 `GetCursorPos` 读数的参数。

### 窗口截图点与子窗口

`App.click(at=…)` 和 `App.scroll(at=…)` 用窗口截图坐标时，目标由原窗口和图上的点确定。应用可能在检查与派发之间重建子窗口。发出第一条指针或滚轮消息前，驱动会复核原窗口身份，在原窗口内按当前几何重新命中接收者。子窗口消失本身不能证明整窗坐标已经失效。

双击的后一次按下和多页滚动的后续消息仍须匹配首次接收者。已绑定的元素和依赖具体控件的等价动作也保留各自的身份检查。应用在原位置放上同名控件时，旧元素引用不能操作新控件。

### 原窗口截图中位于显示器外的像素

窗口图像可能包含当前显示器无法显示的客户区。对这样的像素，`App.click`、`App.scroll` 和定向拖动先按原图和窗口的当前平移得到坐标，再在原窗口内检查实际接收者。窗口尺寸改变、保留图像外的点、错误的客户区和消息装不下的坐标仍会失败。仅凭屏幕坐标为负不能判定目标无效。元素的可用性与可见性检查保持独立。

[按钮消息](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-lbuttondown)使用客户区坐标，[滚轮消息](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-mousewheel)携带有符号的屏幕坐标。此前，窗口定向输入和全局指针共用显示器范围检查，导致图像内的有效像素在确定接收窗口前就被拒绝。[坐标投影](../os_adapter/windows/Sources/Control/NativeCapturedPointerFrame.cs)现在只在依赖物理显示器的路线检查该条件。桌面图像和 `Computer` 全局指针仍只能落在显示器上。该改动不会把窗口移回屏内或把鼠标移到目标位置。

### 共享窗口表面的处理

验证已绑定的 UIA 元素时，先沿原始视图查找所属窗口。原始父级查询中断时，再从同一元素沿[控件视图](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomation-get_controlviewwalker)查找能确认原窗口的祖先。两种视图的节点范围不同，详见微软的[自动化树概述](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-treeoverview)。如果已经确认元素属于别的窗口，或先前交付的引用仅供观察，不使用控件视图覆盖这个结论。

普通截图点单击会在实际接收窗口内查找覆盖原点的按钮。无须应用或框架名称匹配。同级控件和祖先均支持这一命中、按钮只有一个明确主动作时，驱动才提供 [Invoke](../os_adapter/windows/Sources/Control/Click/NativeCapturedPointClick.cs)。调用前再次核对同一控件与当前命中。查不到或存在歧义时保留坐标路线，右键、双击和强制指针也保留原手势。

[元素命中](../os_adapter/windows/Sources/Control/NativeWindowElementHit.cs)在桌面点落入遮挡窗口时，沿保留的 UIA 身份回到当前接收窗口。选中标签页可以在自动化树中包含正文，标签头矩形只表示标题区域。此时按原目标、同级控件和其余祖先确定候选点。编辑框内部不独立接收输入的布局面板可承载正文，仍须排除其独立子控件。滚轮单独判断滚动区域。同一窗口内明确命中其他独立控件时，优先寻找原元素内部的其他位置。仅有矩形重叠、桌面光标位于其他窗口、缺少可选的 UIA 命中信息时，只要原控件、接收窗口和实时客户区位置仍相符，就向原位置派发。控件命中与事件路由由原应用处理。

在部分非前台 WPF 窗口，先取得局部捕获，分别从关联线程和目标线程验证捕获拥有者，再从同一接收窗口的相邻像素发一次无按键移动，最后在请求点按下或滚动。这个移动会改变悬停，回执用 `localMouseEntry` 记录准备。控件由应用命中，SDK 不调用 WPF 控件的事件分发函数。[SetCapture 文档](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcapture) 的保证范围是当前线程的窗口，关联队列下的跨线程行为只在通过实测和本次双向检查时使用。[WPF 的鼠标输入处理](https://github.com/dotnet/wpf/blob/v8.0.34/src/Microsoft.DotNet.Wpf/src/PresentationCore/System/Windows/InterOp/HwndMouseInputProvider.cs#L1170-L1254) 可帮助理解捕获与坐标的影响，不代表所有目标使用同一版本。

部分 Chromium 表面会在原始鼠标按下后自行激活窗口。后台优先使用已核实的主动作。可见按钮须与目标点和控件身份一致。空编辑框在排除密码框、复核空值、[命中对象](https://learn.microsoft.com/en-us/windows/win32/api/oleacc/nf-oleacc-iaccessible-acchittest)和身份后可使用 [MSAA 默认动作](https://learn.microsoft.com/en-us/windows/win32/api/oleacc/nf-oleacc-iaccessible-accdodefaultaction)。对尚未取得局部焦点的文档编辑框，按需准备本地焦点，并在执行主动作前重新核对控件与位置。如果取得局部焦点后默认动作消失，且点击尚未派发，则在原范围内重新解析，尝试定向点击。已有文字时点击位置会影响插入点，不能用任意默认动作代替。要求原始指针或无法使用等价主动作时，按当前客户区和接收窗口派发。若点击为文档建立了局部焦点，后续输入可以复用，结束点击时仍须释放按键和捕获。应用仍可能自行置前或忽略消息，需检查回执和实际结果。

### 窗口局部激活

Windows 的[系统前台](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow)和[特定 GUI 线程的活动窗口、焦点与捕获](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguithreadinfo)分别观测。后台窗口可以在自己的线程中保持活动。读取、等待和不需要焦点的控件操作不会为此预先发送激活通知。

- 文档输入和原生菜单按需准备。操作前核对原窗口实例、进程、窗口代次、线程及当前队列。此前的点击或其他调用已经使目标具备合适的局部焦点时，直接复用。若同一后台线程的另一个窗口处于活动状态，向本次指定的窗口准备并复核接收者。不能把前一个窗口当成本次的键盘目标。
- WPF 和具有 Scintilla 子视图的编辑器只在原窗口缺少接收者时尝试恢复局部焦点。同一进程、同一 GUI 线程中属于另一窗口的焦点不妨碍原窗口恢复。宿主可能响应 `WM_SETFOCUS` 却没有选中编辑器。当接收者仍然缺失且原视图与文档仍然有效时，驱动允许宿主通过一次局部激活选择子视图。必须复核实际焦点、编辑器自身的焦点状态和文档标识。不会按视图数量猜测目标。
- 需要激活时向指定窗口发送一次 [WM_ACTIVATE](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-activate)，随后核对本路操作所需的局部接收者。准备通知本身不传入字符。回执记录每次实际尝试的准备动作。用户切回窗口或发生新的前台操作时，原调用的接管检测和清理规则继续生效。
- 活动窗口、桌面前台和窗口层级可能分别变化。某些窗口处理激活通知时会自行抬高层级。在确认目标越过了原来位于其上方的窗口、双方仍为原来的普通窗口且操作仍归 SDK 时，驱动只用 [SetWindowPos](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) 将目标降回该窗口下方，保留位置、大小、前台和所有者顺序。回执在准备阶段记录这次调用，并通过 `desktop_changes.target_order` 报告已观察到的层级变化。纠正在通知之后发生，无法保证首帧不可见。
- 激活状态由应用和 Windows 维护。两次输入之间无需关联线程、常驻计时器或缓存编辑器。后续调用包括新客户端都重新检查当下状态。正常结束、取消、断连或 SDK 退出，默认不发送失活、清空焦点或切换到隐藏窗口的指令。成对释放、捕获、修饰键、菜单循环和临时剪贴板仍按各自的归属处理。
- 保持局部激活可能让建议列表、快速打开框和未提交编辑延续。需要确定、取消或保存时，应执行相应业务动作并检查结果。后台输入仍按原有规则选择路线，只有显式调用 Computer 的全局输入方法才使用全局事件。

### 文档内的输入和替换

应用级组合键使用当前局部接收者。有些应用保留了能接收字符的子窗口，但主窗口的快捷键循环已失去局部焦点。[接收者准备](../os_adapter/windows/Sources/Control/NativeWindowKeyboardWin32.cs)允许原窗口在首次按下前恢复局部焦点，并在准备后重新解析接收者。没有观察到焦点变化时保留可投递地址。明确指定编辑器、文档和元素的操作仍受原绑定约束。回执分别记录 `localFocus` 准备和实际键盘派发。

[文档接收者](../os_adapter/windows/Sources/Control/NativeWindowDocument.cs)把键盘消息接收窗口、无障碍提供程序窗口和具体编辑器分开管理。已实测的网页表面是 Chromium 的窗口和文档组合。其他应用是否满足这些条件取决于它们提供的原生窗口和无障碍能力。无需安装浏览器扩展、打开调试端口或为每个应用编写控件回调。

有些编辑器通过不占屏幕面积的节点接收键盘输入。此时用文档、对象身份和局部焦点确定接收者。`Element.focus()` 可复用已有的局部焦点，或为原文档编辑器准备焦点。编辑节点缺少矩形时，可在所属文档内请求刷新。该位置只用于观察，不参与选择输入目标。Windows 的路径查询支持 UIA 控件类型及树中显示的角色名，例如 `textField` 和 `editor`。多个候选仍需进一步定位。`text-input` 描述输入能力。

**第一次读取时窗口已被完全遮住。** [Chromium 的遮挡处理](https://github.com/chromium/chromium/blob/main/content/browser/renderer_host/render_widget_host_view_aura.cc#L816-L865)可能将网页的提供程序窗口转到隐藏父窗口。枚举顶层窗口的子 HWND 因此会遗漏当前网页。[驱动](../os_adapter/windows/Sources/Objects/NativeAccessibleReference.cs)先在原框架内查询 UIA 文档。仅在文档内容尚未出现时才对原框架客户区发起只读 MSAA 命中查询，并在原预算内短暂等待提供程序发布结构。查询本身即使报告 COM 错误，后续结构仍可能更新。查询结果不绑定目标，也不触发点击。最终输入仍要逐项核实文档、接收者和动作。已有文档不重复请求中心点，避免替换提供程序刚计算的命中结果。单独的不可用网页不会阻止读取外框、工具栏或窗口图像。

1. 每次按当前窗口、GUI 线程和文档重新解析接收者。Element 先核对原对象是否已经处于文档的实际焦点分支。需要时才请求该对象的焦点，随后核对 UIA 焦点和 MSAA 接收者。App 使用当前编辑器。自定义编辑器可能没有标准文本角色，此时保留可取得的焦点对象和原窗口局部焦点，仍向原窗口发送字符。UIA 的只读或禁用标记可排除直接修改属性的路线。仍能向原接收者发送键盘消息时，由应用处理。原接收者已经失焦且无法恢复、或已经失效时，不再向其他控件发送正文。
2. 在可能改写文字的每个 Unicode 标量之间复核接收者。目标的窗口过程可能先于网页处理程序返回。[Chromium 的命中查询](https://github.com/chromium/chromium/blob/main/ui/accessibility/platform/browser_accessibility_manager.cc#L1914-L1959)可以先返回缓存对象，再异步计算命中结果。驱动请求提供程序更新，观察长度或选区变化。过滤字符等静默编辑可以利用[同一文档内的只读查询](../os_adapter/windows/Sources/Control/NativeDocumentRefresh.cs)观察提供程序是否继续处理请求。查询点不参与选定输入目标，不向应用发送附加鼠标事件。这项观察有实现依赖，不能证明网页业务逻辑已经完成。 若在有界等待后仍未观察到进度，重新核对原接收者及操作归属，继续投递余下文字。若已切换到另一输入框，保留已发进度并停止。
3. 对有独立可写范围的编辑器，整段替换只选择该编辑器的 [DocumentRange](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomationtextpattern-get_documentrange)，复核焦点、选区和当前端点。页面可能先公布完整选区，再在 `selectionchange` 回调内切换编辑器。驱动会尝试观察更新，并在发送首字符或 Delete 前复核接收者。实测选区末端可能越过同一文字节点的空边界。[CompareEndpoints](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomationtextrange-compareendpoints) 的返回值只表示顺序。仅在额外范围仍属于原编辑器，且确认没有文字和嵌入对象时允许这个尾部。禁止凭长度相等断定全选。清空使用已配对的 Delete，回执可包含两个 `keyEvent`。原生 Edit 的 `WM_CLEAR` 仍以一个命令记录。空值可以对应折叠选区。若取不到可用范围、全选无法确认或编辑器自己缩小了选区，先核对原目标，再对同一接收者发送一次配对的 Ctrl+A，释放修饰键后派发正文或清空命令。若期间焦点已转到邻框，就无法继续向原框派发。
4. 已经派发的前缀不会重发。接收者改变、用户接管、消息回执丢失等中断原因分别记录。字符数未变本身不会中断输入。最后一个字符发出后，在剩余预算内请求一次有界刷新，下一次读树仍可能遇到旧快照。发送成功仅表示完成派发，应用可能过滤、替换或忽略字符。
5. 完成或中断后释放本次输入占用，保留应用自己形成的编辑状态。用户接管后的焦点优先。不能恢复已经改变的网页内部选区、撤销栈或业务数据。

### 原生窗口菜单

普通左击已折叠的弹出按钮时，驱动复核展开状态并使用 `ExpandCollapse.Expand`。拆分按钮的主操作、切换和选择各自保留原语义。XAML 菜单头有时还会公开同名、同区域的模板按钮，直接调用它的 `Invoke` 可以正常返回却没有展开菜单。只有在确认它是不可聚焦、非独立控件的装饰子项且直接父项是可展开的菜单栏条目时，点击才使用该父项的展开动作。显式指定的动作仍按原绑定执行。

右键按指定窗口的鼠标消息派发。一个 UIA 菜单项可能同时出现在主窗口和多个弹窗里，父链却只经过其中一个弹窗。驱动保留各窗口的独立引用，父链未能确认归属时，从原弹窗反查同一运行时标识并比较原对象。窗口关闭或元素被替换后，旧引用失效。

在弹窗截图中单击左键时，驱动从该弹窗查询命中点上的菜单项。唯一命中且派发前仍能确认同一项时，可用 `ExpandCollapse.Expand` 展开折叠的子菜单，用 `Invoke` 执行命令。未能确定等价动作时保留定向指针路线。强制指针、右键和多次点击保留原手势。写后读取跨越多个窗口时，原操作的交还记录保留到交还完成。读取进程更换后，同一窗口的新根引用可用于补读缺失的树，已有截图继续保留。

`open_menu()` 需要展开菜单。若已确认同一项处于展开状态，回执会标明目标已满足，避免再次点击收起它。灰色项也可以收到菜单导航输入。SDK 核对当前高亮项后交由系统处理 Enter，既不跳过指定项也不强行发送业务命令。仅有离屏标志或缺少边界信息时仍会查找可调用的对象动作。

App 的方向键或快捷键可以改变菜单层级。随后选择菜单项时，驱动核对当前所有者、弹窗句柄、菜单句柄和高亮项。接手已打开的菜单时无需本会话的打开记录。若右方向键已展开子菜单，可以继续按元素选择其子项。若左方向键已经收回子菜单，选择父项时不会再为旧弹窗发送一次 Escape。

[菜单操作](../os_adapter/windows/Sources/Control/Directed/DirectedMenu.cs)在原窗口的菜单栏、可见弹出窗口、菜单项和当前层级之间核对身份。进入时使用 [SC_KEYMENU](https://learn.microsoft.com/en-us/windows/win32/menurc/wm-syscommand)，随后向原窗口队列投递成对的导航键。重新选择父级时只逐层收起已确认属于这一路径的更深弹窗。应用处理命令，SDK 不发送猜测的命令编号。读取时同一个可见子菜单只保留一次，菜单栏入口仍然可用。

[GetMenuBarInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getmenubarinfo) 可以核实具体菜单项和弹出窗口。系统创建弹出窗口时可能先把它显示到顶层。驱动确认身份后将它放回目标窗口所在层级，无法保证首帧不可见。失去所有者时，只在原菜单仍然活跃并属于原窗口的情况下尝试结束菜单模式。应用自绘菜单、托盘菜单、标题栏系统菜单和动态菜单要按各自实际机制验证。

## 临时剪贴板

对象粘贴需要临时借用系统剪贴板。[备份实现](../os_adapter/windows/Sources/Control/Directed/DirectedClipboard.cs)在工作进程和独立输入进程中各保存同一版本的可恢复数据。原剪贴板内容不通过管道传输，不写入日志或磁盘。两次快照会增加临时内存占用，尤其是在原内容为大图时。原有格式无法安全保存时，不清空原内容。

1. 仅在窗口定向粘贴时启用备份。驱动把本次粘贴的原窗口、接收者和工作进程的消息窗口绑定到同一请求。备份进程为本次粘贴新建一个消息窗口，工作进程以它的名义打开并清空剪贴板。[EmptyClipboard](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-emptyclipboard) 将所有权赋给打开时指定的窗口。原版本变化后停止发布。发布完成后复核发布窗口与 [剪贴板序列号](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getclipboardsequencenumber)，在投递前向独立进程确认这一版本。
2. [OpenClipboard](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-openclipboard) 可因其他读者占用而失败。投递前短暂观察可用性，接收者查询可能调用应用代码，查询后再试取一次锁。若其他读者抢先取得锁，仅在准备阶段有界等待并复核接收者。实际投递前必须释放锁，控件仍需自己取得锁。对原生编辑器只投递一次 `WM_PASTE`。对普通编辑框，驱动结合选区与长度区分正常替换、只删除了选区以及原本为空且仍为空。后两种情形中，非空粘贴请求缺少实际插入的证据，报告 `execution_unknown` 并保留已经派发的事实。
3. 收到早期回复、派发超时或工作进程退出时，接收者可能仍在读取。没有观察到进度时，存活的进程先复核接收者身份，再从独立队列向它发送一次有超时的 [WM_NULL](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-null)，给原消息处理程序最多一秒的完成时间。文档的原剪贴板非空时，若未确认消费，即使窗口早退也给渲染端保留自发布起一秒的读取机会。等待期间不占剪贴板锁，所有权变化会终止额外等待。嵌套消息循环、延迟异步读取或持续卡死时，响应不能证明已经消费。
4. 正常结束时由工作进程恢复，最后一个格式交给系统后，在解锁前设置完成信号。工作进程或驱动退出时，独立进程取得剪贴板锁，同时检查完成信号和[当前所有者](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getclipboardowner)。仅当恢复未完成且仍为本次专用窗口所有，才从独立快照恢复。这也能处理清空后尚未发布，以及仅恢复部分格式时的中断。若独立进程先退出，工作进程仍有原快照。已销毁的发布窗口须与临时序列号同时核对。用户新复制的内容拥有优先权。显式 `Computer.paste` 继续保留其全局发布的文本。
5. 网页编辑器的 Ctrl+V 可能在窗口过程返回后才读取。临时文档粘贴允许原剪贴板非空。两个进程都必须能保存同一版本的全部格式。工作进程在原预算内最多观察两秒，读取长度变化只是进度线索。恢复后才取数的程序仍可能读到恢复后的内容。显式 `press_key("ctrl+v")` 使用现有剪贴板，不发布新内容。网页可能主动取消粘贴。文档等长替换、未读到长度变化或无法取得可选观察数据时，保留已派发和消费未确认的回执。
6. 系统剪贴板是共享资源。发布、目标读取和恢复之间仍有时间差，其他应用可能读取临时内容，用户同时复制也可能改变目标实际读取的数据。两个持有快照的进程同时退出、锁长期被占用、格式无法物化或返回数据失败时，不能承诺无损恢复。

## 接管和崩溃

用户继续在另一个前台窗口打字时，后台目标仍有资格接收操作。驱动在请求开始、准备前、按下前、长动作分段和清理时复核归属。前台变化单独记录。用户在目标按下鼠标或目标处于前台且出现新的输入活动时，旧请求让出控制。持按拖动额外检查真实指针是否移入露出的目标。观测是事件与采样的组合，不能承诺保住第一次点击。

### 处理正在按住的按钮

实机上遇到过这样的情况。SDK 按住按钮 A，用户立即点击按钮 B。应用把用户的松开送到了仍持有捕获的 A。即使驱动一次松开都没有发，A 仍可能执行。只提高采样频率无法消除这类竞争。

- 后台拖动准备按下时，驱动尝试在目标客户区显示[接管提示](../os_adapter/windows/Sources/Control/Directed/DirectedDragHandoff.cs)。[SetWindowPos](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) 把提示放在目标之上、遮挡应用之下，不激活窗口。首帧绘制有色边框和可接管区域，下一帧再排版文字。应用可以在按下时自行取得捕获，因此等到观察到捕获才开始显示会留下竞争窗口。普通点击、滚轮和前台拖动无需这项准备。
- 提示首帧可用即继续，最多等待 600 毫秒，并为原请求内的队列准备和接近移动预留 120 毫秒。实机冷启动时，创建窗口和首次绘制曾用时 302–309 毫秒，原先的 300 毫秒上限会提前撤下接管区域。驱动用 `dragHandoff` 记录提示。确认已显示时记为 `invoked`，未确认时记为 `possible`。后者本身不阻止按下。输入所有者独立观察真实指针和用户活动，按下前仍复核接收者与接管状态。实际准备了接近移动时另记 `localMouseEntry`。如果目标不可见或提示未就绪，极快的移入与单击仍可能先到应用。
- 指针移入或用户按下时提示请求交还。按下先到提示时，通过 [WM_MOUSEACTIVATE](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-mouseactivate) 消费这次按下。用户可以等提示消失后继续原操作。SDK 不把用户的第一次点击补发到应用，不接收键盘正文。提示与捕获由同一独立进程持有，取消完成后关闭，进程退出时窗口也随之销毁。
- 应用可以在按下或松开时同步处理布局和选区。两次边界消息使用与点击相同的 500 毫秒上限。移动消息的上限仍为 100 毫秒。发送前还会取当前命令剩余时间。接收者超时不能证明消息未执行，不能自动再发送一次。
- 进入后立即离开可能发生在常驻驱动两次采样之间。独立进程将接管决定写入本次手势的独立事件，原连接在状态查询和下一步之前也会检查它。旧动作结束后关闭事件。
- 应用可能在相同的 HWND 上先释放，再为另一次操作取得捕获。输入进程以[进程外事件通知](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook)跟踪[捕获结束](https://learn.microsoft.com/en-us/windows/win32/winauto/event-constants)。发现新捕获时，交还不能将其作为之前的按下取消。事件是异步的，控件仍可在检查和清理之间改变状态。
- 发送者选中队列按钮路线后，在变更按钮之前通知常驻驱动。备用线程仅在此时尝试关联仍处于后台的队列。它不会发送另一份按下或松开。发送进程异常退出且报告过借用时，备用线程检查原按钮。若线程已过期，启动时的就绪状态不能充当本次清理回执。用户正在持按时不清除物理按键，也不为了恢复而重新关联到用户的前台队列。
- 发送者在应用完成按下、移动后记录当前捕获并回报给常驻驱动。已确认没有捕获也要记录。一直未取得捕获的拖动仍交给原接收者。只有先取得再放弃捕获时，才在原客户区内重新命中。两端分别观察捕获的结束。应用在本次事件处理中直接转移、放弃或在同一控件重取捕获时，下一步使用处理后的结果。上一条消息已返回，下一条尚未派发时另一次捕获的归属不明。此时终止原操作，不能仅按 HWND 相等向它发送 UP 或取消。即使退出的发送者已经失去全部句柄，驱动仍需单独归还旧操作在后台队列借用的同步按钮位。
- 用户可能在应用尚未返回按下或移动消息时接管。发送者和驱动从捕获开始时就跟踪窗口代次，不把接管后新出现的捕获追认为原手势。未确认的同步回调仍可能在超时后继续。恢复方在原接收者上有界等待，再检查当前归属。不会重放旧动作。
- [进程外事件](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook)按序异步送到 SDK 的观察线程。实测应用在一次移动内放开又重新取得同一窗口的捕获，旧通知可能比消息回执晚到。[事件时间戳](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nc-winuser-wineventproc)的毫秒精度无法区分这一先后关系。保留非空捕获前，SDK 向自己的[观察线程发送通知](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.windowsformssynchronizationcontext.post?view=netframework-4.8.1)，在命令剩余预算内等待至多 20 毫秒。迟到的回调只结束自己的等待。该处理不能对外部线程提供原子性保证，超时也不撤销已派发的输入。
- 实测即使真实鼠标静止，窗口激活时也可能收到[移动消息](https://devblogs.microsoft.com/oldnewthing/20031001-00/?p=42343)，进而把旧拖动从 A 转到 B。第一次拖动还可能在接管时才准备取消代码。显示接管提示之前，SDK 在自己的发送进程中[提前准备](https://learn.microsoft.com/en-us/dotnet/api/system.runtime.compilerservices.runtimehelpers.preparedelegate)清理委托。前台变化立即唤醒原发送者，发送者复核归属后取消配对，仍保留失联轮询。独立应用在激活时刚好开始另一次捕获，也可能产生相同的进程外事件序列。只有失去捕获的窗口收到 [WM_CAPTURECHANGED](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-capturechanged) 的新窗口参数。发送者不据此猜测 B 应当被取消。
- 应用在激活处理期间可能先释放捕获，再由同一窗口重新取得。激活通知也可能早于应用释放旧捕获，即使键盘焦点已经改变也可能如此。收到持按回执后，目标窗口夺得前台时，若仍观察到同一捕获或暂时没有捕获，发送者先核对已有的捕获记录，再[等待应用处理前台通知](https://devblogs.microsoft.com/oldnewthing/20161118-00/?p=94745)。做法是给原接收者发送一次 [WM_NULL](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-null)，通过 [SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw) 最多等待 120 毫秒，再核对窗口身份与队列。[首次队列采样](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguithreadinfo)与捕获结束通知有时间差。首次读到旧窗口、随后收到结束通知时，仍要查看激活后的结果。若原来持有捕获且现在已空，按交还处理。只有两次都观察到相同捕获且未发现中途结束时才可以取消。处理取消消息期间也可能产生新捕获，发送者会在返回后复核，不向另一个控件追加取消。超时或发现无法归属的捕获时保留清理未知。该复核只反映本次采样，不能证明之后不会再有变化。

| 场景 | 清理策略 | 调用方可依赖的事实 |
| --- | --- | --- |
| 正常松开、显式关闭、手势到期 | 仍有原连接、控件可用、未接管时，尝试一次对应松开 | 通过 `releaseDispatch` 判断是否已派发。已结束不等于业务成功 |
| 持按期间接管 | 停止旧手势。对仍属于旧操作的捕获，向原应用发送 [WM_CANCELMODE](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-cancelmode)。不代发可能触发按钮的 UP | 已确认交还时为 `scope="app"`、`endReason="user_takeover"`、`releaseDispatch="notDispatched"`。旧句柄不能继续移动 |
| 单击或拖动步骤之间出现无法归属的捕获 | 保留新捕获，原配对只处理自己的按钮位。点击回执保留前一条 DOWN，不再补发 UP | 已发 DOWN 的点击保留 `partial`。主动结束拖动时若无法确认清理，会返回 `execution_unknown`。原连接若已停用，旧句柄查询可能返回 `stale_target`，不得借查询重建手势 |
| 激活时捕获发生变化且归属不明 | 停止旧手势并结束 SDK 自己的预留，保留应用的现有捕获。原窗口先结束旧捕获、重新取得捕获后才激活的情况单独处理 | 旧手势状态为 `unknown`，`releaseDispatch="notDispatched"`。请求结束或仍有旧手势时关闭 SDK 会报告 `execution_unknown` 和清理未确认。不会重发 UP。此时应检查应用当前状态 |
| 读取成功后按计划更换 UIA 进程 | 仅在原请求仍有效、读取有完整回执、旧进程和输入进程均存活且能确认退出旧进程时保留原 App 手势 | 后续移动仍校验原窗口。不会重发按下、延长持按时限或保留旧 UIA 对象 |
| 客户端退出、工作进程意外退出或管道断开 | 存活的驱动或所有者终止旧配对。后台按键只在原对象上平衡释放，跳过用户已按住的同键 | 不重发原动作，不自动切至全局，不把原目标换成当前前台 |
| 常驻驱动退出 | 独立输入进程观察父进程句柄及管道关闭，结束活动配对，撤销自己借用的状态 | 应用不需要等待 SDK 重连 |
| 输入进程退出 | 驱动确认旧进程已退出，复核保留的窗口和线程，只用已记录的进入阶段、借位和捕获信息执行有限清理 | 恢复路径不重放 DOWN 或鼠标 UP。已开始且结果未知的松开保持未知 |
| 目标延迟返回或忽略取消 | 对可能仍在处理中的消息，有界等待队列响应，再复查捕获。原窗口仍持有同一后台捕获且没有接管时，才尝试释放它 | 超时不证明未执行。未确认清理需保留不确定性，不能将上次输入自动再发一遍 |

### 客户端可能整组退出时

客户端所在的 Windows [作业对象](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)可能一次性[终止整组进程](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-terminatejobobject)。若默认输入进程也在其中，应用可能保留捕获和本地按下状态。实测被遮挡的计算器原值是 `5`，SDK 按住 `3` 时客户端整组结束，之后用户点击 `7` 得到过 `53`。SDK 的窗口消失无法证明应用已交还。

**Windows MCP 已自动托管默认驱动的输入进程。** [MCP 监督端](../interface_adapter/mcp/windows_input.py)在可丢弃的执行作业之外为每个默认驱动连接单独预留输入进程。工作进程只收到单次连接地址。重连使用新地址，已有显式托管配置优先。握手计入原连接预算。请求取消、驱动退出或执行作业结束后，监督端负责关闭相应的输入进程，并收集清理结果。此项保护依赖监督端和输入进程的生命周期。它没有改变普通 Python 客户端的启动方式。

**自行管理客户端整组退出时应使用独立托管。** 由生命周期更长的上层程序在创建客户端前进入 [`windows_input_guard`](../computer_use_engine/windows_guard.py) 作用域。以下代码在上层程序中运行。`agent_task.py` 是使用同一安装目录中 `Computer()` 的客户端脚本。若启动方还为客户端创建作业对象，应当只把客户端及其后代加入待终止的作业，并保持上层程序与输入进程存活。

```python
import subprocess
import sys

from computer_use.windows_guard import windows_input_guard

with windows_input_guard() as client_env:
    subprocess.run([sys.executable, "agent_task.py"], env=client_env, check=True)
```

- 每个作用域服务一条 SDK 输入连接。将返回的环境只传给该客户端，等待它退出后再离开作用域。并行或重新启动的客户端各自创建作用域。上层程序可能还没启动客户端就撤销任务，此时退出作用域会关闭等待中的输入进程。
- [独立输入进程](../os_adapter/windows/Sources/Runtime/Directed/DirectedInputGuard.cs)使用随机、本地、单连接的[命名管道](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights)。访问控制限定当前账户，拒绝网络访问。两端分别核对[客户端进程](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getnamedpipeclientprocessid)和[服务端进程](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getnamedpipeserverprocessid)、同一登录会话和相同的驱动路径。管道承载与默认输入进程相同的配对操作。需要托管的连接失效时，不会自动改用普通子进程或全局输入。
- 两端连接时就保留[对方进程的句柄](../os_adapter/windows/Sources/Runtime/Directed/DirectedInputPeer.cs)。对于由其他程序启动的进程，仅申请查询和等待权限。在本机 .NET Framework 上，仅使用 `Process.GetProcessById` 可以检测进程结束，却可能无法取得 `ExitCode`。现在使用同一份句柄[等待退出](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject)并[读取退出码](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodeprocess)。正常退出说明输入进程自行完成了清理。明确报告清理失败时保留不确定性。输入进程异常终止时，仍存活的驱动用原配对记录尝试清理。
- 客户端整组退出时，输入进程通过原驱动进程句柄和管道断开识别失联，处理仍属本次操作的捕获、按键和剪贴板，然后退出。上层程序也可以通过关闭控制管道请求交还。无法确认清理时，Python 作用域会报告错误。已有客户端异常时，清理错误附加到原异常。
- 没有自动安装服务、创建计划任务或改变 Windows 的进程归属。`subprocess.run` 本身不创建隔离作业。如果启动方、客户端和输入进程都被同一个外层作业终止，仍没有存活组件可以继续清理。

这些措施覆盖可观察的接管和单个 SDK 进程退出。所有相关进程同时被强杀、机器断电、目标长期无响应、目标自定义的内部状态、无法取得恢复所需的系统资源都超出此保证。没有通用 API 可以撤回已经进入应用的业务逻辑。用户接管后应停止同一任务的后续调用，SDK 不持久封锁未来的新请求。

## 待补齐的后台能力

进程内输入虚拟化暂缓。当前优先验证已运行窗口的进程外路线。目标程序无需引用 SDK。

- **交还应用**　接管或客户端异常退出后，检查用户下一次有效点击是否按预期生效。系统捕获已释放时，应用仍可能保留未完成的手势。还需验证最后一个守护进程也退出时的行为。
- **坐标和派发**　检查排队按下与松开的消息位置、嵌套取消息、跨屏缩放、弹窗和拖出原窗口后的接收者。保留实际已发送的事件，避免重放。
- **键盘和前台隔离**　分别验证组合键、输入法组字与直接插入文本。同步检查前台文字、焦点、鼠标位置、活动边界和悬停通知。
- **独立输入状态**　上表中的全局查询仍指向真实桌面，应用写入的指针位置和活动范围也可能影响用户。依赖这些状态的操作需单独验收。其他合格的后台路线继续使用。

## 验证

在空闲、已登录的专用 Windows 桌面上构建驱动。测试会启动自己的窗口，用自动化的前台输入作对照，故障测试会结束本次测试拥有的 SDK 子进程。各组依次运行，每次选用新的输出目录。

```powershell
uv run --no-dev computer-use-build
uv run python tests/manual/windows_directed_input.py results/directed
uv run python tests/manual/windows_directed_input.py results/click-gap --click-gap
uv run python tests/manual/windows_directed_input.py results/press-gap --press-gap
uv run python tests/manual/windows_directed_input.py results/foreground-navigation --navigation
uv run python tests/manual/windows_directed_input.py results/activation-gap --activation-gap
uv run python tests/manual/windows_reverse_queries.py results/read-position observe
uv run python tests/manual/windows_reverse_queries.py results/read-nested nested
uv run python tests/manual/windows_reverse_queries.py results/press-before interrupted
uv run python tests/manual/windows_reverse_queries.py results/press-after marker
uv run python tests/manual/windows_guard_lifetime.py results/guard-lifetime
uv run python tests/manual/windows_app_held_drag.py --output results/held
uv run python tests/manual/windows_app_held_drag.py --output results/recycle --recycle-read-worker
uv run python tests/manual/windows_background_matrix.py results/wpf wpf
uv run python tests/manual/windows_background_matrix.py results/wpf-chords wpf-chords
uv run python tests/manual/windows_background_matrix.py results/edge-chord edge-chord
uv run python tests/manual/windows_background_click.py results/shortcuts --scenario shortcuts
uv run python tests/manual/windows_background_matrix.py results/wpf-move-app wpf-move-app
uv run python tests/manual/windows_background_matrix.py results/wpf-peer-app wpf-peer-app
uv run python tests/manual/windows_background_matrix.py results/wpf-peer-element wpf-peer-element
uv run python tests/manual/windows_background_matrix.py results/wpf-move-element wpf-move-element
uv run python tests/manual/windows_background_matrix.py results/wpf-move-tab wpf-move-tab --quiet
uv run python tests/manual/windows_background_matrix.py results/wpf-entry-press wpf-entry-press --quiet
uv run python tests/manual/windows_background_matrix.py results/wpf-handoff wpf-handoff
uv run python tests/manual/windows_background_matrix.py results/wpf-delayed-frame wpf-delayed-frame
uv run python tests/manual/windows_background_matrix.py results/slow-down wpf-slow-down
uv run python tests/manual/windows_background_matrix.py results/slow-up wpf-slow-up
uv run python tests/manual/windows_background_matrix.py results/timeout-down wpf-timeout-down
uv run python tests/manual/windows_background_matrix.py results/timeout-up wpf-timeout-up
uv run python tests/manual/windows_background_matrix.py results/slow-entry wpf-slow-entry
uv run python tests/manual/windows_background_matrix.py results/stalled-entry wpf-stalled-entry
uv run python tests/manual/windows_background_matrix.py results/stalled-exit wpf-stalled-exit
uv run python tests/manual/windows_background_matrix.py results/slow-owner win32-slow-owner
uv run python tests/manual/windows_background_matrix.py results/slow-reserve win32-slow-reserve
uv run python tests/manual/windows_background_matrix.py results/owner-unavailable win32-owner-unavailable
uv run python tests/manual/windows_background_matrix.py results/chrome-hit chrome-hit
uv run python tests/manual/windows_background_matrix.py results/edge-hit edge-hit
uv run python tests/manual/windows_background_matrix.py results/menu-parent menu-parent
uv run python tests/manual/windows_background_matrix.py results/menu-traverse menu-traverse
uv run python tests/manual/windows_background_matrix.py results/menu-disabled menu-disabled
uv run python tests/manual/windows_background_matrix.py results/menu-existing menu-existing
uv run python tests/manual/windows_background_matrix.py results/menu-keyboard menu-keyboard
uv run python tests/manual/windows_background_matrix.py results/menu-hybrid menu-hybrid
uv run python tests/manual/windows_background_matrix.py results/menu-parent-key menu-parent-key
uv run python tests/manual/windows_background_matrix.py results/menu-back-key menu-back-key
uv run python tests/manual/windows_background_apps.py results/calculator-point calculator-point
uv run python tests/manual/windows_background_matrix.py results/menu-first menu-first
uv run python tests/manual/windows_background_apps.py results/native-menu-first native-menu-first
uv run python tests/manual/windows_background_apps.py results/explorer-menu-point explorer-menu-point
uv run python tests/manual/windows_background_apps.py results/explorer-menu-click explorer-menu-click
uv run python tests/manual/windows_background_apps.py results/explorer-menu-open explorer-menu-open
uv run python tests/manual/windows_background_apps.py results/explorer-menu-expand explorer-menu-expand
uv run python tests/manual/windows_background_apps.py results/wps-text-save wps-text-save
uv run python tests/manual/windows_background_apps.py results/wps-cell-save wps-cell-save
uv run python tests/manual/windows_background_matrix.py results/menu-transient menu-transient
uv run python tests/manual/windows_background_matrix.py results/chrome-tab chrome-tab
uv run python tests/manual/windows_background_matrix.py results/chrome-cold chrome-cold
uv run python tests/manual/windows_background_matrix.py results/edge-cold-image edge-cold-image
uv run python tests/manual/windows_background_matrix.py results/chrome-cold-key chrome-cold-key
uv run python tests/manual/windows_background_matrix.py results/chrome-redirect-replace chrome-redirect-replace
uv run python tests/manual/windows_background_matrix.py results/edge-shrink-replace edge-shrink-replace
uv run python tests/manual/windows_background_matrix.py results/edge-keys edge-keys --quiet
uv run python tests/manual/windows_background_matrix.py results/edge-continuity edge-continuity
uv run python tests/manual/windows_background_matrix.py results/chrome-continuity chrome-continuity
uv run python tests/manual/windows_background_matrix.py results/edge-peers edge-peers
uv run python tests/manual/windows_background_matrix.py results/chrome-peers chrome-peers
uv run python tests/manual/windows_background_matrix.py results/chrome-slow-switch chrome-slow-switch
uv run python tests/manual/windows_background_matrix.py results/edge-progress edge-progress
uv run python tests/manual/windows_background_matrix.py results/chrome-rich-click chrome-rich-click
uv run python tests/manual/windows_background_matrix.py results/edge-rich-replace edge-rich-replace
uv run python tests/manual/windows_background_matrix.py results/chrome-aria-replace chrome-aria-replace
```

`--click-gap` 仅在 SDK 测试副本已完成 DOWN 回报后暂停 280 毫秒，再让驱动继续正常执行。比较原控件保持捕获、应用自行重新捕获同一控件、应用改由另一个控件捕获，以及原本没有捕获却在两次派发之间取得首次捕获的情形。另用不带延迟的正常构建覆盖移动处理内的续接、转移和放弃、移动处理外的新捕获以及发送者或驱动退出。

`--navigation` 只适合无人操作的专用交互桌面。独立编辑框完全覆盖后台窗口，每次输入先按下、松开 End，再输入一个测试字符。测试同时检查 48 次定向点击、每个字符之前的按键完整性、最终文本、焦点和鼠标位置。回执只保存计数、校验结果和测试窗口标识。

`edge-continuity` 和 `chrome-continuity` 在会因失焦关闭建议列表的页面输入、读取、关闭客户端，再由新客户端选择并确认。检查只发了一次激活通知，页面没有额外失焦，建议只提交一次。`edge-peers` 和 `chrome-peers` 在同一 GUI 线程的两个窗口间交替使用 App 和 Element，每次检查活动窗口、焦点及两边的正文。

`wpf-peer-app` 和 `wpf-peer-element` 把同一后台线程的另一个窗口设为活动窗口，检查原窗口能恢复自己的编辑框，第二次输入复用焦点，另一窗口正文不变。

要在 Notepad++ 上验收首次后台输入，将环境变量 `CUA_TEST_NOTEPADPP` 指向已解压的官方 x64 便携版目录，运行 `uv run python tests/manual/windows_background_apps.py results/notepadpp-cold notepadpp-cold`。该用例复制独立的可执行文件和本地配置，打开两个临时文档。窗口被完全遮住后才首次访问 SDK，核对输入、左移、再次插入后的正文与插入点，并检查后两次调用没有重复准备。

`wpf-move-app` 和 `wpf-move-element` 分别用 App 和 Element 在失活后执行导航。后者在真实插入点距末尾一个字符时点击被遮挡的编辑框，检查仅一次按下和松开、插入点移到末尾、相邻控件不变。`wpf-move-tab` 对选中标签页中的同一编辑框重跑。使用 `--quiet` 时额外检查前台按住 Shift 不会把后台导航变成扩选。

可用同一脚本分别运行 `wpf-return`、`wpf-horizontal`、`edge-raw`、`chrome-raw`、`edge-custom`、`edge-silent`、`edge-occupied`。检查焦点与键入记录，同时核对目标的按键计数、页面内容或粘贴次数。使用 `edge-app-switch` 和 `edge-slow-switch` 检查接收者切换后的中止边界。

`wpf-entry-press` 在后台取得局部捕获后、准备移动前暂停测试发送者，等前台编辑器收到按下并捕获。检查原按钮只点击一次，相邻按钮不响应，前台仍持有自己的捕获。`--press-gap` 暂停按钮状态已就绪的测试发送者，等前台编辑器确认松开后再继续普通点击或拖动，检查两类操作的同步按键和配对释放。正常构建还验证在消息处理期间或两次派发之间松开、按住前台按钮时中断后台发送、用户接管时继续按住 Ctrl 等情况。测试只在测试窗口上制造全局输入负载，需独占测试桌面。

`--activation-gap` 在临时测试副本中，等到读取旧捕获后、复核归属前收到捕获结束通知，逐例记录是否命中这个时序。应用主动释放后应报告已交还。慢速或立即重取同一窗口时应报告无法确认旧动作的清理结果，保留新捕获。三种情况都不能追加松开。

`--recycle-read-worker` 在临时目录构建一份 SDK 测试副本。它在持按取图成功后要求更换 UIA 进程，校验进程号确实变化、原手势继续移动且只松开一次。四个提示窗口的延迟用例也在独立副本运行。`wpf-delayed-frame` 用唯一控件标识定位，首帧至少延后至第 360 毫秒，检查用户接管后原按钮未触发、相邻按钮仍可正常点击。另外三个用例分别延后显示、阻塞启动、阻塞退出，检查派发记录、窗口是否仍可见、捕获是否交还和实际按下与松开次数。测试不会编辑已构建的 SDK 或目标应用。

两个 Win32 延迟用例在独立副本中分别延后首次就绪和预留，回执只有原键盘路线的一次派发。另一个用例让首个空闲发送进程明确报告不可用，回执应记录首条路线未发和后续路线派发。三组中遮挡窗口的编辑框都必须从 `abc` 变为 `abc5`，前台继续接收测试文字。

临时剪贴板的故障用例需使用剪贴板为空的专用测试桌面。它只在原内容为空时写入可辨认的测试格式，结束时只清除自己留下的测试数据。

```powershell
uv run python tests/manual/windows_background_matrix.py results/edge-paste edge-paste
uv run python tests/manual/windows_background_matrix.py results/chrome-paste-cancel chrome-paste-cancel
uv run python tests/manual/windows_guarded_job.py results/supervised
uv run python tests/manual/windows_guard_lifetime.py results/guard-lifetime
uv run python tests/manual/windows_paste_recovery.py results/clipboard-faults
uv run python tests/manual/windows_background_click.py results/clipboard-series --keyboard --scenario paste --repeat 16
```

[粘贴回归](../tests/manual/windows_paste_recovery.py)还在普通编辑框已经收到 `WM_PASTE`、尚未读取内容时安排一次竞争读取。将它与不持有锁的相同空编辑框对比，分别检查内容、派发次数、原格式和用户焦点。

[整组退出测试](../tests/manual/windows_guarded_job.py)让测试客户端创建私有作业，只结束它自己及它启动的进程。分别在拖动、组合键和目标尚未读取临时剪贴板时中断。另测启动方提前关闭后，原环境不会触发未托管的按下。

[托管进程生命周期测试](../tests/manual/windows_guard_lifetime.py)保留客户端，分别结束托管作用域、启动方、输入进程。先从原应用观察到取消和捕获释放，再查询旧句柄。验证旧手势不能续用，随后用新的托管连接在原窗口完成一次新的按下与松开。

[故障回归](../tests/manual/windows_directed_input.py)从接收窗口读取真实事件顺序、同步键表、系统指针和捕获。另用前台窗口检查输入与焦点。浏览器用独立测试配置与本地页面，检查网页收到的点击、相邻控件、文档是否取得焦点和文字是否变化。控件已收到消息、SDK 已确认派发、业务结果与人手一致是不同的结论。

下列命令比较同一驱动的窗口队列实验和原路线。用新进程运行各个用例，避免沿用原连接的设置。画布用例要求已安装 Inkscape，在临时配置里打开一份测试 SVG。它会做前台全局正对照和交还后的用户输入，遮挡期间只调用对象输入。结果目录中的 `frame*.png` 是测试应用返回的画面，`result.json` 包含时间、回执、选区和前台编辑器的核对结果。

```powershell
$previous = $env:COMPUTER_USE_WINDOWS_QUEUED_POINTER
try {
    $env:COMPUTER_USE_WINDOWS_QUEUED_POINTER = "1"
    foreach ($case in "surface", "surface-vacant", "surface-busy", "surface-still", "surface-blocked",
                       "surface-buttons", "probes", "observe", "nested", "interrupted", "marker") {
        uv run python tests/manual/windows_reverse_queries.py "results/on-$case" $case
    }
    uv run python tests/manual/windows_background_canvas.py results/on-mixed mixed
    $env:COMPUTER_USE_WINDOWS_QUEUED_POINTER = "0"
    uv run python tests/manual/windows_reverse_queries.py results/off-surface surface
    uv run python tests/manual/windows_background_canvas.py results/off-mixed mixed
} finally {
    $env:COMPUTER_USE_WINDOWS_QUEUED_POINTER = $previous
}
```

在有驱动构建工具的源码树里，可在上面的开关开启时将 `surface-refuse-down` 和 `surface-refuse-up` 加入循环。这两项仅在独立的 SDK 副本模拟拒绝入队，另存测试驱动的哈希。其他用例可以直接使用安装包。

严格的 `uv run python tests/manual/windows_reverse_queries.py results/parity parity` 会要求接收应用直接查询当前位置、指定点命中和异步按钮状态均与虚拟输入一致。现有实现未通过这组断言。原路线在画布用例中也可能失败。保留失败时的原始结果，不用再次点击修正本次选区。

不需要桌面时可运行下列测试。可移植测试覆盖原生协议与受控端口，不能替代实机验收。

```sh
dotnet run --project tests/native/windows/IntentTests.csproj
uv run pytest tests/regression/test_windows_virtual_input.py tests/regression/test_app_held_drag.py tests/regression/test_windows_input_guard.py
```

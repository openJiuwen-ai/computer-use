# 实时桌面接口

桌面助手为全局 Hybrid 任务启用 `Runtime("hybrid", task_pointer=True)`。指针随这一轮的 SDK 连接启停，无需发送额外的输入或观察。普通 SDK 调用默认关闭持续显示，限定窗口模式不接管全局指针。Windows 优先让系统将持续标记排除在录屏之外，不支持时在 SDK 截图期间短暂隐藏标记。

提供一个由多个调用方共享的电脑操作运行时。支持 Windows 和 macOS 桌面前台操作，macOS 还可指定窗口。使用本仓的 `computer_use` SDK 和随包安装的 Pillow。上层决定模型、提示词、历史、何时思考、何时调用和何时结束。

在仓库根目录按 [SDK 说明](../../README_CN.md) 安装当前工作树并准备驱动。Windows 需要已解锁的交互桌面，macOS 需要辅助功能和屏幕录制权限。实时接口随 SDK 一同安装，使用子模块 `computer_use.realtime_interface`。

## 读取与执行

```python
from computer_use.realtime_interface import Runtime

with Runtime("hybrid") as desktop:
    current = desktop.observe(timeout=10)
    text = current.text
    jpeg = current.image.jpeg if current.image else None
    following = desktop.observe(after=current, timeout=3)
```

一个受控桌面共享一个实例。进入 `with` 后开始后台采样，退出时关闭采集和 SDK 连接。调用接口同步返回，宿主可在线程中调用。每个实例有一个串行写入通道，不同实例和不同进程之间没有全局互斥。

下例展示如何连接宿主提供的文本增量流。只有确认属于设备命令的内容才传给执行器。自然语言、推理、控制信号和模型结束原因由宿主处理。

```python
def step(desktop, generate_commands):
    frame = desktop.observe()
    picture = frame.image.jpeg if frame.image else None
    deltas = generate_commands(frame.text, picture)
    receipts = desktop.execute_stream(deltas, frame=frame)
    feedback = desktop.observe(after=receipts[-1]) if receipts else frame
    return receipts, feedback
```

- `execute(line, frame=...)` 接受一条命令，返回一个 `Receipt`。
- `execute_batch(commands, frame=...)` 接受完整命令的序列，例如 `["key cmd+a", "type 新内容"]`。
- `execute_stream(chunks, frame=...)` 接受任意分片的文本增量。遇到换行就派发，支持 CRLF。正常耗尽时末行可以没有换行。上游截断或取消时应抛出异常，以免把残缺末行作为完整命令交付。上游异常会传播，之前的回执可通过事件读取。
- 两种批量接口都返回按顺序排列的回执元组。首条完整命令到达才占用写入通道，批内不与其他批次交错。命令失败后返回已尝试的回执，后续命令尚未执行。宿主负责释放上游网络流、读取新观察并继续决策。运行时不会自动重放任何输入。
- 同一批次使用同一份决策观察。某步依赖新界面时，调用方可以结束当前批次，再用新观察发起下一批。

## 按需观察与窗口范围

[异步 Agent](../../computer_use_agent/async_agent/README.md) 设置 `interval=None, prefer_diff=True, action_gap=0.02`。原生截图流保持打开，调用 `observe` 时才采样前台树并选择画面。同一批输入结束后读一次反馈。macOS 全局鼠标点击后，紧接的键盘输入会补足从点击返回起算的 200 毫秒，给新窗口接收焦点的时间。后续观察和连续点击不受这项等待影响。需要独立新样本时传 `after=上次观察`，不带参数可复用覆盖最近回执的样本。

`observation.state()` 返回本次应用、标题、原始树和图像尺寸。桌面模式还会尝试提供核对过的插入点或选区，位置从第 1 行、第 1 列开始。`observation.state(after=上次实际交付的观察)` 可返回相同窗口的未变化摘要或差异。Agent 以模型实际看到的观察为基准。换窗口或压缩历史后重新交付当前树。保留的原始观察和元素引用不受展示变化影响。

指定窗口需要同时传 `Runtime(app="应用名", title="精确窗口标题", interval=None)`。首次选中时置前一次。随后 `observe()` 和 `latest_image()` 采样时不会再要求置前父窗口，以免打断临时编辑或弹出菜单。需要重新聚焦时可显式执行 `focus_window`。完整观察使用该窗口同一次 `App.read(view="both", allow_foreground=False)` 的树、图像和绑定。键盘输入明确传入窗口，鼠标引用留在读取它的 SDK 连接上。跨应用查询、切换与整屏拖动限桌面模式。`execute` 可传 `cancel=threading.Event()`，宿主叫停时置位，派发前核对一次。已送达系统的输入可能继续完成。

调用 `latest_image()` 可以在两次决策间单独检查界面变化。全局 Hybrid 模式按前台窗口所在屏幕取帧，纯截图模式使用主屏。指定窗口模式只返回该窗口的截图。采样不读取前台无障碍树，不推进观察历史，也不替换动作绑定。可选参数 `thumbnail_size=(384, 216)` 在压缩 JPEG 前生成固定尺寸的 RGB 缩略图，保存在 `Screenshot.thumbnail_rgb`。

`observation.window_refs` 只包含本次观察公开的窗口编号。`observation.window_bounds` 提供原窗口在屏幕上的 `(x, y, 宽, 高)`，无可靠数据时为 `None`。`observation.resolve_label("文本")` 在本次树中按名称、描述或值精确定位唯一控件，歧义时报告错误。

## 动作协议

| 指令 | 含义 |
| --- | --- |
| `click 42` | 在原观察中解析编号。Windows 使用绑定控件的鼠标点击。macOS 桌面上的复选框或同窗口菜单项调用一次 AXPress，显式鼠标点击用 `click 42 left` |
| `click 530 280` | 点击交付 JPEG 中的像素，左上角为原点 |
| `double 42`、`right_click 530 280` | 双击、右击，两种寻址均可 |
| `scroll 42 down 0.5`、`scroll 530 280 left` | 在指定目标滚动，默认一页，方向为 up、down、left、right |
| `scroll down 3` | 在截图中心向下滚动三页，需要截图 |
| `drag 30 40 90 80` | 两个端点均为当前截图像素 |
| `key enter`、`key ctrl+a`、`key cmd+a` | 向当前系统键盘焦点发送单键或组合键，修饰键按当前平台选择 |
| `type 北京站`、`type "第一行\n第二行"` | 输入普通文本或 JSON 字符串。Windows 盘符路径用原文，如 `type C:\Work A\notes.txt`。带引号的合法 JSON 始终按 JSON 转义。含换行、制表符、直引号、双空格、双连字符或连续三点时用 SDK 粘贴 |
| `paste "文本"` | 显式使用 SDK 剪贴板输入 |
| `replace 42 "新值"` | 用原绑定控件的全文替换能力输入单行文本，保留首尾空格 |
| `select "原文"` | 支持该能力的 macOS 驱动在当前聚焦编辑器中选中唯一匹配的原文。完整值必须在决策观察中可见且仍未改变。重复、截断或无法确认时不改用按键重试 |
| `open "应用名"` | 通过 SDK 请求该应用的前台窗口。用后续观察确认实际效果 |
| `list_apps`、`list_windows` | 可加查询词。`receipt.feedback["result"]` 返回当前目录 |
| `open window=3` | 使用当前观察中的窗口编号，在读连接上置前 |
| `open "@window:3"` | 使用本次目录查询返回的窗口引用，在写连接上置前。两套编号独立 |

`Runtime(activate_controls=True)` 允许 macOS 桌面模式按控件类型选择激活方式。按钮、链接和静态文字优先使用全局鼠标，原生驱动确认同窗口遮挡时可选用原控件的 AXPress。下拉菜单等优先使用原生激活。每次只派发一种操作，显式鼠标命令仍走鼠标路径。

指针命令可显式使用 `click_xy`、`double_xy`、`right_click_xy`、`scroll_xy`。坐标保持交付图片的像素尺度。滚动量也可写成 `pages=0.5`。文本需要保留首尾空格或包含双引号时建议用 JSON 字符串。

## 观察与时间线

- Windows 前台 `type` 以原生单行 Edit 或单段 RichEdit 的当前选区为目标时，在满足条件的控件上整段写入并核对完整字段。回执 `verified` 仅表示字段与预期一致，保存结果需要另外核实。写入后若发生截断或无法验证，返回 `execution_unknown`，不自动重放。其他编辑器沿用现有输入方式，回执可能只有 `dispatched`。
- `Runtime("ax")` 通过 SDK 的窗口目录识别前台应用。Windows 根据活动窗口句柄区分同一应用的多个窗口，读取精简 UIA 树，可能省略离屏分支、重复容器文本和详细排版。编号先在原观察内核对，再在原应用会话中以 SDK 的绑定元素执行。前台模式下 SDK 可置前所选窗口。
- `Runtime("image")` 只读取主显示器的实时截图。默认原生帧流 30 FPS，JPEG 长边上限 `max_side=1600`，不放大小图。相同原生帧复用编码。坐标通过原帧的尺寸、原点和缩放换算。
- 全局 Hybrid 的截图跟随前台窗口。窗口横跨多屏时，macOS 按全局点、Windows 按物理像素选择窗口覆盖面积最大的屏幕。优先使用同次无障碍观察的窗口范围，缺少范围或只检查画面变化时使用系统前台窗口。切屏或分辨率变化时重新订阅，原观察上的坐标仍按原帧换算。旧驱动缺少选屏能力时仍报告主屏。
- `observation.state()["screen"]` 中的 `display`、`origin`、`scale`、`pixels` 和 `window` 可用于排查选屏和坐标映射。窗口范围采用桌面空间的左上角与宽高，缺失时为 `null`。模型仍以当前 JPEG 左上角为原点，坐标范围取决于 `width` 和 `height`。
- `Runtime("hybrid")` 为默认模式。树或输入发生变化时，画面必须在本次树读取后得到确认。输入之后首次读到的树没变化时，并行复读前台树和选择截图。如果树已变更，重新检查画面时间。默认任一通道缺失时 `observe` 报错。两个来源的采样有时间差，无法保证界面已稳定。
- `AX:` 表示单个界面的采集状态。附属界面暂时消失时保留主窗口的有效树和原始诊断。
- 桌面 Agent 在 macOS 和 Windows 上启用 `allow_image_fallback=True`。前台树缺失或读取暂时不可用时，观察中保留截图和 `issues`，`state()["accessibility"]` 为 `"unavailable"`，保留当次 SDK 返回的缺失报告，不提供旧元素引用。macOS Agent 需要当次报告和截图，Windows 允许明确标记的纯图观察。缺少截图、权限错误或存在未确定的准备效果时仍会报错。
- 后台采样目标间隔 `interval=0.18` 秒。默认相邻设备请求在上一条回执后至少间隔 `action_gap=0.05` 秒，可设为零。普通菜单项点击后只给下一次输入补足 330 毫秒。连续采样时输入回执会唤醒采样线程，批内下一条动作无需等待完整的新观察。AX 读取和引用点击共用同一 SDK 会话，访问该会话时会互斥。
- `observe()` 返回覆盖最近回执的最新样本，必要时等待。`after=frame` 或 `after=receipt` 要求采样开始于指定对象完成之后。跨越回执的旧采样标记为 `crossed`，重新采样。截图还会核对原生确认时间，落后时先等新确认，再尝试重建帧流一次。确认可以来自未变化的像素，不能推断应用已经完成业务操作。
- `frames_since(frame.id)` 无阻塞返回期间保留的观察，默认 `frame_history=8`。即使缓存淘汰，调用者手中的原观察依然可在同一实例中使用。
- `events_since(cursor)` 按序返回新事件，下一次传入上次最后一项的 `seq`。默认 `history=2048`，超出后淘汰最旧事件。事件包括采样、跨越回执的采样、采样失败、请求、调用 SDK、收到回执。按 `frame_id` 可关联原决策。日志只保存在内存，包含原始输入。长期归档由宿主消费事件和帧并自行管理。
- `started_ns`、`dispatch_ns`、`finished_ns`、`at_ns` 均用 `time.perf_counter_ns()`，与 Agent 日志同源。`dispatch_ns` 表示准备完成后进入 SDK 输入调用的时间，解析或定位失败时为空。原生帧的 `captured_at`、`confirmed_at` 使用 Unix 秒，不能直接与单调时钟相减。Windows 桌面流支持用 `checkpoint()` 请求新的真实采样，即使像素未变也可更新确认时间。
- `Receipt.ok` 表示该请求获得正常回执。`read` 是目录查询。`feedback` 可含本次图像位置、语义点击、粘贴通道、窗口来源和 SDK 观察状态。`dispatched` 仅表示派发，`verified` 遵循 SDK 验证范围，`requested` 表示应用前台读取请求已返回。出错时检查 `request`、`code`、`detail`、`effect`、`impact` 和可能存在的 `action_receipt`。对部分生效或状态未知的输入，应结合新观察判断。

## 本地测试

从仓库根目录在已安装 SDK 的环境执行。测试以模拟连接代替真实桌面输入。

```sh
python -m unittest discover -s computer_use_engine/realtime_interface/tests
```

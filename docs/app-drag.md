# 窗口定向分段拖动

`App.begin_drag()` 补齐窗口范围的分段输入和反馈。它与 `Computer.begin_drag()` 共用
`DragGesture`、原生配对生命周期和状态查询，但保留不同的输入目的地。

| 能力 | Computer 手势 | App 手势 |
| --- | --- | --- |
| 输入范围 | 系统全局鼠标 | 按下时绑定的原应用、原窗口 |
| 移动 | `move_to(target)` | 同签名，目标必须属于原窗口 |
| 移动后新图 | `move_and_observe(target, app=app, window=ref)` | `move_and_observe(target)` 默认观察原窗口 |
| 原生状态 | `status()` | 同签名，仍查询创建手势的原连接 |
| 结束 | `release()` 或上下文退出 | 同签名，释放仍定向原窗口 |
| 期限 | 按下起 1–60 秒；不自动续期 | 相同 |
| 失败 | 保留已派发动作，不自动重放 | 相同；不切换成全局输入 |
| 分段输入原生范围 | macOS、Windows、Linux X11/XTEST | macOS、Windows、Linux X11；按驱动能力协商 |

三个后端复用同一组公开方法和通用 MCP。分段 App 手势始终定向原窗口。Linux Wayland 尚不支持本流程。

Windows 的一次性 `app.drag(start, end)` 和分段 `app.begin_drag(start)` 共用原窗口的按下、移动、释放和异常清理机制。
两端可使用该窗口的截图点、Element 或二者的组合。元素起点需要能确认接收拖动的控件。
终点提供释放位置。Windows 驱动在每次移动和松开前读取原线程的捕获。未观察到捕获时，定向拖动保留原按下控件。控件转移捕获时，后续事件跟随新的接收者并重新转换客户区坐标。若应用提前释放捕获，驱动只在原窗口内重新命中。已知终点时，可直接使用一次性调用。

Windows 后台拖动开始前，原窗口客户区会显示接管提示。鼠标移入即可交还，第一次按下可能被提示消费。等提示消失后即可继续操作。

用户切换前台、切回目标或把真实指针移入露出的目标时，驱动结束旧手势。已确认交还的状态包含 `scope="app"`、`endReason="user_takeover"` 和 `releaseDispatch="notDispatched"`。旧手势不能再移动。异常断开时，存活的输入进程会尝试取消未完成的按下，避免合成一次点击。启动方可能一次终止整组客户端进程时，可使用[独立托管](windows-directed-input.md#客户端可能整组退出时)保留交还能力。显式释放、正常关闭和手势到期仍会尝试配对松开。详见 [Windows 定向输入](windows-directed-input.md)。

```python
app.read(view="both")
handle = app.element("滑块")
end = app.point((380, 130))  # 本次观察中读到的释放位置
result = app.drag(handle, end)
```

## 三端执行机制

| 后端 | Computer 全局手势 | App 窗口定向手势 |
| --- | --- | --- |
| macOS | 系统鼠标事件 | 向原进程发送窗口定向事件 |
| Windows | `SendInput`，由固定输入线程持有配对 | `SendMessageTimeoutW` 在原窗口内跟随原线程的鼠标捕获，捕获结束后重新命中 |
| Linux X11 | XTEST，由独立输入进程和监督者持有配对 | `XSendEvent` 向原 XID 发送进入、按下、移动、松开和离开事件 |

Windows 在每步把虚拟屏幕位置换算成当前接收者的客户区坐标。子窗口移动不会使虚拟指针跟着跳动。
X11 的进入和离开事件用于更新接收控件内部的指针位置，不移动系统鼠标、不请求键盘焦点或全局抓取。
这些平台机制都属于同一套公开手势接口，调用方不需要直接构造操作系统事件。

手势绑定原窗口及进程生命周期，目标失效后不会将清理事件改投到新窗口。
Windows 的定向消息超时，或 X11 输入进程在释放确认前断开时，可能无法确定松开是否已送达。
此时保留 `unknown`，不把“没收到确认”当作“没执行”，也不自动重发可能已经送达的松开。
X11 若松开已确认而后续离开事件失败，会保留 `releaseDispatch="dispatched"`，同时如实报告未完成的清理。
遇到这种状态应先观察实际界面和错误信息；不要继续移动旧手势或直接假定可以开始下一次输入。

## 调用与坐标

同一窗口图片上的起点和终点都已确定时，优先用一次 `app.drag(start, end, window=ref)`。
需要看到中间状态才能决定下一步时，再用分段手势。两种方式都要核对目标区域的实际变化。

在 macOS 的 AppKit 实测中，应用可以在收到定向移动后就结束 `NSDraggingSession`，
此时 SDK 仍有配对释放的责任。一次性拖动已知终点，确认原进程新出现唯一的全屏拖影后，
SDK 会直接向原终点派发配对释放。
分段手势的中间位置可能已被应用当作落点。需要悬停一段时间才接受的目标，在两种路线下都可能拒绝。
出现回弹或会话提前结束时，先完成配对释放并核对接收区域，避免重复拖放。

在 macOS 拖动原生文件图标时，其他窗口可能接收系统投放。SDK 在确认起点或已知终点被遮挡时，
可能短暂将原应用窗口置前。检测到用户另选前台后会放弃归还。
原生应用仍可能在拖影回弹时自行回到前台。文件移动应核对源目录与目的目录。
参见[接收者与落点的验证](design/macos-directed-pointer.md)。

先用 `computer_use` 读取窗口，让模型收到图片。下面的 `app`、`ref` 来自该次读取，
示例坐标须替换为实际图片中的点。在下一次 `computer_use` 调用中：

```python
gesture = app.begin_drag((120, 240), window=ref, timeout=60)
feedback = gesture.move_and_observe((260, 240))
```

MCP 自动交付该步的动作回执、新图、坐标来源和原生状态；即使赋值给变量、不调用 `print` 也会呈现。
本次工具调用结束、模型看到新图后，再在下一次调用中决定移动或松开。
后续 `move_to` / `move_and_observe` 的元组坐标，
属于原窗口最新交付图片；保留的 `app.point()` 仍使用其原图片映射。不能将桌面坐标或别的窗口
图片坐标直接混入。`status().position` 则是原生屏幕坐标，不是图片像素；
App 手势记录的是事件位置，不代表系统鼠标指针已经移动。

后续调用复用同一 Python 命名空间里的 `gesture`，输入范围由创建它的 SDK 对象决定。
需要观察状态时调用 `gesture.status()`，SDK 会自动打印结果。完成后调用 `gesture.release()` 并重新读取窗口核对结果。
普通 `begin_drag()`、`status()`、`release()` 不会额外触发截图；MCP 不会重排脚本中的动作，也不会替模型判断对齐。
直接使用 SDK 时，`move_and_observe()` 会打印移动回执、观察摘要和采样状态，同时返回 `DragFeedback`。详细调用和部分失败处理见
[MCP 指南](mcp.md#拖动与视觉反馈)。

## 持按状态与控件响应是两件事

App 手势的 `holding` 表示驱动已经派发原窗口的按下，配对释放尚未发生。
它不保证系统全局左键位为 1，也不保证控件已经接受拖动。

支持此协议的三端 App 手势状态还携带 `scope` 与 `releaseDispatch`。后者为 `dispatched` 时表示已调用释放时接收者的
松开事件传输；`notDispatched` 表示没有派发，例如原接收者已不可验证。此时 `released` / `expired`
仍准确表示 SDK 配对手势已终结、不能继续移动，但不能据此确认控件收到松开。旧驱动可不返回
这两个字段，缺失不是成功证据。

macOS 的窗口定向 `CGEvent.postToPid` 可以发送完整 down / dragged / up 序列，
但不能据此推断 `[NSEvent pressedMouseButtons]` 会改变。Apple 明确说明该属性报告的是
设备及合成输入的即时状态，独立于已经送达的事件流。
[Apple 文档](https://developer.apple.com/documentation/appkit/nsevent/pressedmousebuttons)

例如 2026-12-08 核对的 Chromium main 事件转换会另读该属性构建鼠标按钮 modifiers；
因此收到 `leftMouseDragged` 和页面读到 `buttons=1` 并不是同一个条件。
这是所核对版本的机制说明，不能代替任意应用的接收端实测。
[Chromium 源码](https://chromium.googlesource.com/chromium/src/+/5976cdabe798e20df43241ee16880b00019dd91f/components/input/web_input_event_builders_mac.mm)

分段接口没有解除这个既有 `App.drag` 的兼容限制，也没有通过偷偷发送全局 down 来补按。
必须依据控件实际位置、数值或保存结果判断任务是否完成。任务允许全局输入时，调用方可以明确
选择 `Computer` 路线；要求非全局的任务不能用全局路线冒充成功。

Windows 和 X11 同样区分定向事件与系统按钮状态。Windows 可在后台队列提供与定向鼠标消息相符的同步按钮状态。`GetAsyncKeyState` 查询的是全局按键状态。X11 定向事件携带 `state`，`XQueryPointer` 查询系统状态。收到事件、控件接受拖动、业务结果成功是三个不同结论。
原窗口或进程身份失效时，清理只处理原接收者；不会为了补一次松开而向当前前台或系统鼠标发送事件。
[Windows 按键状态](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getasynckeystate)；
[X11 定向事件](https://xorg.freedesktop.org/archive/X11R7.5/doc/man/man3/XSendEvent.3.html)。

## 验证边界

回归应分别覆盖原窗口绑定、途中取图、跨调用持按、期限、取消与退出释放、失效后拒绝继续输入、
错误回执以及没有全局降级。原生接收端应记录实际 down / dragged / up 和系统按钮状态。

真实控件验收还必须核对页面与独立持久结果。只按事件类型工作的 AppKit 探针通过，
不能替代要求 `buttons=1` 的浏览器控件验收；定向技术探针也不能替代自然用户入口验收。

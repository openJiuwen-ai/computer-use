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
| 当前分段输入原生范围 | macOS；其他驱动明确拒绝 | macOS；其他驱动明确拒绝 |

## 调用与坐标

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
图片坐标直接混入。`status().position` 则是原生屏幕坐标，不是图片像素。

后续调用复用同一 Python 命名空间里的 `gesture`，输入范围由创建它的 SDK 对象决定。
需要观察状态时显式调用 `print(gesture.status())`；完成后调用 `gesture.release()` 并重新读取窗口核对结果。
普通 `begin_drag()`、`status()`、`release()` 不会额外触发截图；MCP 不会重排脚本中的动作，也不会替模型判断对齐。
直接使用 SDK 时，调用方处理返回的 `DragFeedback`。详细调用和部分失败处理见
[MCP 指南](mcp.md#macos-拖动与视觉反馈)。

## 持按状态与控件响应是两件事

App 手势的 `holding` 表示驱动已经派发原窗口的按下，配对释放尚未发生。
它不保证系统全局左键位为 1，也不保证控件已经接受拖动。

新 macOS 状态还携带 `scope` 与 `releaseDispatch`。后者为 `dispatched` 时表示已调用原接收者的
松开事件传输；`notDispatched` 表示没有派发，例如原接收者已不可验证。此时 `released` / `expired`
仍准确表示 SDK 配对手势已终结、不能继续移动，但不能据此确认控件收到松开。旧驱动或其他平台可不返回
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

## 验证边界

回归应分别覆盖原窗口绑定、途中取图、跨调用持按、期限、取消与退出释放、失效后拒绝继续输入、
错误回执以及没有全局降级。原生接收端应记录实际 down / dragged / up 和系统按钮状态。

真实控件验收还必须核对页面与独立持久结果。只按事件类型工作的 AppKit 探针通过，
不能替代要求 `buttons=1` 的浏览器控件验收；定向技术探针也不能替代自然用户入口验收。

# 实时桌面接口

提供一个由多个调用方共享的电脑操作运行时。当前面向 macOS 全局前台模式，使用本仓的 `computer_use` SDK。只依赖基础 SDK 和随包安装的 Pillow。上层决定模型、提示词、历史、何时思考、何时调用和何时结束。

在仓库根目录按 [SDK 说明](../../README_CN.md) 安装当前工作树，准备驱动并授权辅助功能、屏幕录制。实时接口随 SDK 一同安装，使用子模块 `computer_use.realtime_interface`。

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

## 动作协议

| 指令 | 含义 |
| --- | --- |
| `click 42` | 在传入的 AX 观察中解析 SDK 编号 42 |
| `click 530 280` | 点击交付 JPEG 中的像素，左上角为原点 |
| `double 42`、`right_click 530 280` | 双击、右击，两种寻址均可 |
| `scroll 42 down 0.5`、`scroll 530 280 left` | 在指定目标滚动，默认一页，方向为 up、down、left、right |
| `scroll down 3` | 在截图中心向下滚动三页，需要截图 |
| `drag 30 40 90 80` | 两个端点均为当前截图像素 |
| `key enter`、`key cmd+a` | 向当前系统键盘焦点发送单键或组合键 |
| `type 北京站`、`type "第一行\n第二行"` | 输入普通文本或 JSON 字符串。含换行或制表符时用 SDK 粘贴 |
| `paste "文本"` | 显式使用 SDK 剪贴板输入 |
| `open "应用名"` | 通过 SDK 请求该应用的前台读取。用后续观察确认实际展示的窗口 |

指针命令可显式使用 `click_xy`、`double_xy`、`right_click_xy`、`scroll_xy`。坐标保持交付图片的像素尺度。滚动量也可写成 `pages=0.5`。文本需要保留首尾空格或包含双引号时建议用 JSON 字符串。

## 观察与时间线

- `Runtime("ax")` 通过 SDK 的窗口目录识别前台应用，读取完整可见树，省略固定的 SDK 引导文字。保留原始编号、层级、焦点及诊断。编号先在原观察内核对，再在原应用会话中以 SDK 的绑定元素执行。前台模式下 SDK 可置前所选窗口。
- `Runtime("image")` 只读取主显示器的实时截图。默认原生帧流 30 FPS，JPEG 长边上限 `max_side=1600`，不放大小图。相同原生帧复用编码。坐标通过原帧的尺寸、原点和缩放换算。
- `Runtime("hybrid")` 为默认模式。AX 变化时要求画面确认时间不早于该次树读取完成时间。某个通道失败时保留可用通道，并在 `issues` 和 `text` 中报告。两者均不可用时 `observe` 报错。两个来源的采样有时间差，无法保证界面已稳定。
- 后台采样目标间隔 `interval=0.18` 秒。默认相邻设备请求在上一条回执后至少间隔 `action_gap=0.05` 秒，可设为零。输入回执会唤醒采样线程，批内下一条动作无需等待完整的新观察。AX 读取和引用点击共用同一 SDK 会话，访问该会话时会互斥。
- `observe()` 返回覆盖最近回执的最新样本，必要时等待。`after=frame` 或 `after=receipt` 要求采样开始于指定对象完成之后。跨越回执的旧采样标记为 `crossed`，重新采样。截图还会核对原生确认时间，落后时先等新确认，再尝试重建帧流一次。确认可以来自未变化的像素，不能推断应用已经完成业务操作。
- `frames_since(frame.id)` 无阻塞返回期间保留的观察，默认 `frame_history=8`。即使缓存淘汰，调用者手中的原观察依然可在同一实例中使用。
- `events_since(cursor)` 按序返回新事件，下一次传入上次最后一项的 `seq`。默认 `history=2048`，超出后淘汰最旧事件。事件包括采样、跨越回执的采样、采样失败、请求、调用 SDK、收到回执。按 `frame_id` 可关联原决策。日志只保存在内存，包含原始输入。长期归档由宿主消费事件和帧并自行管理。
- `started_ns`、`dispatch_ns`、`finished_ns`、`at_ns` 是单调时钟纳秒。`dispatch_ns` 表示准备完成后进入 SDK 输入调用的时间，解析或定位失败时为空。原生帧的 `captured_at`、`confirmed_at` 使用 Unix 秒，不能直接与单调时钟相减。
- `Receipt.ok` 表示该请求获得正常回执。`dispatched` 仅表示派发，`verified` 遵循 SDK 验证范围，`requested` 表示应用前台读取请求已返回。出错时检查 `request`、`code`、`detail`、`effect`、`impact` 和可能存在的 `action_receipt`。对部分生效或状态未知的输入，应结合新观察判断。

## 本地测试

从仓库根目录在已安装 SDK 的环境执行。测试以模拟连接代替真实桌面输入。

```sh
python -m unittest discover -s computer_use_engine/realtime_interface/tests
```

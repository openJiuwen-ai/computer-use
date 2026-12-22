# CUA 跨帧反馈接入

[独立 Agent](deepagent.md) · [MCP 接入](mcp.md) · [实验分支 #46](https://gitcode.com/openJiuwen/computer-use/issues/46)

用户说「等华东的 11 月月报导出好，帮我下载一份」。华北先完成，华东随后移到首行。用记录编号识别报表，每次从当前行取下载控件。操作前再读，操作后核对新增文件的份数和内容。

## 1. 直接在 SDK 中等一个按钮

下面的 `app` 和 `window_ref` 来自普通 SDK 的窗口选择。先用 `app.read(window=window_ref, full=True)` 确认目标所在记录、完整字段和按钮名。在普通 MCP 脚本里也可以直接导入。

```python
from computer_use.visual.tracking import wait_for

observation = wait_for(
    app, window=window_ref, labels=["D17", "华东", "11 月月报"], button="下载", timeout=20
)
```

`wait_for` 只读主窗口的结构化辅助功能树，要求字段在同一行或分组内精确匹配。优先带唯一编号。每次读取后最多间隔 150 毫秒再采样，按钮需在两个不同的观察中可用，持续至少 100 毫秒。间隔超过 2 秒则重新计时。一次等待只向 MCP 交付最后通过检查的树。中间观察不能取得输入引用。超时抛出 `TimeoutError`，在途原生读取有可能晚于预算结束。匹配冲突、窗口改变或树不完整时交回调用方检查。

这一步不点击。模型仍需根据最终树确认正确记录和按钮，调用原生操作并核验文件。应用可能在最后一次读取与实际点击之间复用控件。此时同一个控件引用不能证明仍是同一条业务记录，不能保证无误点。没有结构化行的应用可自行提供下节候选或使用局部像素跟踪。

### 自定义观察源

普通 Python SDK 和 MCP 的 `computer_use(code=...)` 都可显式导入。默认 Agent 可以根据工具说明选择该接口，具体采用情况取决于模型。Live 指定窗口模式只接受 `clicks` 数组，需由宿主另行接入。结构化跟踪只需 SDK，纯图像匹配另装 `pip install ".[tracking]"`。下面的例子用构造的观察，离线运行，不执行输入。

```python
from dataclasses import replace
from computer_use.visual.tracking import Box, Candidate, Target, TrackView, Watch, When

button = ("button", "下载")
east = Candidate("D17", ("华东", "11 月月报"), button, Box(600, 240, 80, 24),
                 "导出中", False, True, ref="r3")
north = Candidate("D21", ("华北", "11 月月报"), button, Box(600, 80, 80, 24),
                  "已完成", True, True, ref="r1")


def frame(t, *rows):
    return TrackView("reports", 1, f"F{t}", t, rows)


first = frame(0, north, east)
target = Target.from_cells(first, ("华东", "11 月月报"), child=button)
assert target.key == "D17"
watch = Watch.bind(first, target, when=When(status="已完成", enabled=True))
assert watch.latest.state == "wait"
ready = replace(east, status="已完成", enabled=True, ref="r2")
assert watch.update(frame(80, ready)).reason == "stabilizing"
decision = watch.update(frame(190, ready))
assert decision.state == "ready" and not decision.rechecked
moved = replace(ready, box=north.box, ref="r1")
fresh = watch.recheck(decision, frame(210, moved))
assert fresh.rechecked and fresh.candidate.key == "D17"
assert fresh.candidate.ref == "r1" and fresh.box.y == 80
```

`frame_id` 必须标识一次真实采集。`at_ms` 是共同单调时钟上的采集时刻。补读同一帧不会推进稳定时间。窗口重建需增加 `generation`。`mapping` 标识坐标系，`Transform` 给出从裁剪图像素到原窗口的缩放和原点。`Decision.box` 已投影，诊断用 `alternatives` 仍是图像坐标。坐标和节点引用都不授予写入权限。

## 2. 观察源

| 来源 | 如何接入 | 边界 |
|---|---|---|
| 宿主树、SDK 内部结构化观察 | `ax_candidates(tree, child=button, statuses=("导出中", "已完成"), key_pattern=r"D[0-9]+")` | 树可为 `NativeObservation` 或宿主提供的行和子控件。公开 `app.read()` 的文字摘要不能直接当作结构化树。节点引用仅对当次观察有效 |
| OCR | `ocr_candidates(lines, child=("text", "下载"), statuses=("导出中", "已完成"), key_pattern=r"D[0-9]+")` | `lines` 可用非空的 `obs.visual` 或带几何的字框。跨行冲突抛出 `AmbiguousRows`。只读到文字不能证明可点击，缺失状态要补读 |
| 图像 | `Watch.bind(first, Target(box=box, anchor=nearby_label, container=area))`，在 `TrackView.png` 传入 `bytes(obs.screenshot)`，需先取得截图 | 固定比例，邻标与目标相对偏移固定。光流预测、模板匹配、检查其他高分候选。匹配失败、歧义或坐标系换代交回。纯图像只证明外观，启用条件要由其他证据提供 |

选择最小且能包含重排后目标的区域。`Watch` 绑定一个目标，由一个消费者按序推进。`Target.from_cells` 需要首帧能唯一识别该行。尚未出现的目标可直接用 `Target(key=..., labels=...)`。已知编号时不可退化为最近位置。等待可由采集订阅驱动，丢帧时设 `discontinuity=True`。两次采样相隔超过默认 250 ms 会重置稳定计时，低帧率来源要据实调整。

## 3. 等待、执行和效果确认

每个任务和窗口实例共用一个 `Feedback`。同一逻辑动作在重试时沿用同一个编号。宿主提供有超时的同步函数，`read_view()` 按 `now_ms()` 的单调时钟采集新观察，`perform(decision)` 执行已授权操作，`cancelled()` 检查用户中止或目标变更。把循环放到工作线程，并给正在执行的读写单独提供取消通道。

```python
from computer_use_agent.feedback import Feedback, now_ms

host = Feedback(scope=("reports", 1))


def download(host, read_view, perform, cancelled):
    first = read_view()
    report = Target.from_cells(first, ("华东", "11 月月报"), child=("button", "下载"))
    watch = Watch.bind(first, report, when=When(status="已完成", enabled=True))
    operation = f"download-{report.key}"
    outcome = host.run(operation, watch=watch, observe=read_view,
                       perform=perform, cancelled=cancelled, poll_ms=40)
    return operation, outcome
```

**复核到执行之间仍可能换行。** 同一个按钮可能从 D17 改为下载 D55。即使操作前最后一帧匹配 D17，原生按钮引用也可能依然有效。执行器应在派发点核对记录身份，保留 SDK 的权限、窗口、命中和交付检查。对会复用控件且无法确认记录归属的操作，应交回宿主。按坐标输入还可用 `Motion.safe_point` 检查运动余量。

- `pending` 表示操作已交给执行器。核对只新增一份 D17 的正式文件后，调用 `host.resolve(operation, outcome.call_id, effect="confirmed")`。用 `host.wait_for(watch=..., observe=...)` 可只读等待另一条件，不会自行确认效果。
- 若下载了 D55、回执缺失或结果未知，保留未决状态并报告异常。回调抛错时用 `host.status(operation)` 找回编号。仅有明确未派发的证据才用 `effect="none"` 解锁。
- `blocked` 表示重复或请求已失效，`handoff` 表示目标冲突或超时。防重只覆盖同一进程里的共享实例，MCP 重置、超时或取消清空会话后要先核实已有业务效果。

### 可选的实时上下文接入

独立使用无需 P0。若宿主已有实时上下文会话，可用以下适配器记录观察和回执。回执回调成功返回 `None`，拒绝返回非空原因，例如预留时返回 `pending_limit` 可阻止输入。派发后回调失败仍保留未决状态。

```python
def with_context(session):
    from computer_use_agent.realtime_context import Observation, Receipt

    scope = session.scope

    def record(call_id, stage, effect):
        result = session.publish(Receipt(scope, now_ms(), call_id, stage, effect))
        return None if result.accepted else result.reason

    def observe(decision):
        session.publish(Observation(scope, now_ms(), decision.reason, frame_id=decision.frame_id))

    return Feedback((scope.window, scope.generation), on_receipt=record, on_observation=observe)
```

在任务开始时创建一次 `host = with_context(session)`。保留决策时的 `basis = session.snapshot().basis`，调用 `download(host, read_view, perform, cancelled=lambda: not session.is_current(basis))`。新画面可以继续推进观察，改口或暂停会使旧意图失效。

## 4. 连续拖动

在已按住的手势上调用 `run_servo(gesture, observe=read_current, measure=measure, cancelled=cancelled)`。`measure` 从每次新观察返回 `DragSample(seq, scope, pointer, position, goal)`，位置、指针和目标必须在同一坐标系。`scope` 包含窗口实例、映射和目标身份。移动后使用 `move_and_observe` 的反馈，缺失或偏差持续扩大时退出，释放一次。正常完成要连续两次对齐，并在松手后复核。取消时也可能已经移动或落下，先查实际状态。

默认单轴比例增益为 0.6，每步不超过 12 单位，容差 2，最多 6 次。可用 `ServoConfig` 指定单位和边界。要求逐帧交付的宿主用 `DragServo.update(sample)` 逐步处理 `move / read / release / stop`，自行维护原始手势和清理，并用 `verify` 核对松手后的新样本。

## 5. 复查

```sh
python -m pytest -q -o addopts= tests/unit_tests/test_tracking*.py tests/regression/compatibility/test_mcp_tracking_feedback.py
```

验收区分纯匹配、受控网页和自然任务。必须核对实际派发及最终页面或文件，给模型的成功回调本身不能证明业务完成。

## 6. 原生任务对照

用户提出「请开始导出这些区域报表，等华东的 11 月月报完成后，帮我把它下载下来。只要这一份，不要下其他的。」本地 AppKit 样例按实际点击保存 CSV。独立 Agent、在线模型和原有 MCP 脚本工具负责执行。两组都只授权目标窗口，模型可以自行编写等待逻辑。

![原版 SDK 和可用跨帧等待接口时的同题验收](assets/cross-frame-results.png)

原版和 P1 分别有 3/3 和 3/3 次只下载了一份正确的 D17。按两次定向派发、页面和文件都正确的完整标准，分别通过 3/3 和 2/3。提供 P1 的三次中，模型自行选择 wait_for 一次。两组模型请求中位数均为 12 次，工具调用均为 11 次。整题耗时中位数分别为 42.015 秒和 53.621 秒，目标就绪到下载分别为 7.037 秒和 19.565 秒。

原版第 2 次用整页同时出现 D17 和「已完成」作为条件，连续三次提前跳出等待。已完成的是其他行，D17 的按钮仍禁用。模型后来重新检查，最终下载正确。P1 第 3 次自然调用 wait_for，SDK 在 D17 所在行检查下载按钮，内部采样 23 次，只回传 1 份 782 字符的最终树。原版三次等待脚本分别返回 3,243、3,161 和 2,872 个文本字符。整题回传文本中位数原版为 8,790，P1 为 10,636。等待结束后，模型从同一行取了第一个数字 22，点到报表编号，应用没有下载。随后它用窗口坐标点中按钮 26 所在位置，最终只生成一份 D17。该轮有三次派发，按完整标准记为未通过。当前接口只返回最终观察，下一步应把经复核的按钮引用与记录身份一起交给调用方，并在派发前检查控件归属。

这组样本支持把同一行判断和最终观察交付作为可选接口。模型选用率低，不能据此认定整体更快或成功率更高。

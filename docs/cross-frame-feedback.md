# CUA 跨帧反馈接入

[独立 Agent](deepagent.md) · [MCP 接入](mcp.md) · `experimental`

用户说「等华东的 11 月月报导出好，帮我下载一份」。华北先完成，华东随后移到首行。用记录编号识别报表，每次从当前行取下载控件。操作前再读，操作后核对新增文件的份数和内容。

## 1. 等到指定记录的按钮可用并点击

用 `app.read(window=window_ref, full=True)` 找到用户指定的记录。选同一行的稳定字段，优先带唯一编号。不填变化中的状态、控件序号或行号。

```python
result = app.click_when_ready(
    window=window_ref, labels=["D17", "华东", "11 月月报"], button="下载", timeout=30
)
```

用户说「等华东的 11 月月报导出好，帮我下载一份」。模型在窗口里读到记录 D17 后，通过已有的 `computer_use` 工具执行上面的 Python 代码。`app` 由 `computer.app(app_id)` 绑定。直接用 Python SDK 也执行同一行，无需注册同名工具。超时默认 20 秒，可设为 0.001 至 60 秒。

- **指定记录的操作**。`labels` 只放能唯一标识记录的稳定字段，`button` 单独填按钮标题。文件名即使是链接，也可以用来定位旁边的按钮。独立按钮仍用 `app.element(...).click()`。
- **模型如何发现方法**。使用随仓库提供的桌面进程时，Agent 看到禁用的行按钮或多个同名按钮，会附上 SDK 例子。对明确列出单元格的表格，还会给出至多四行字段与按钮的编号对应关系。比如 `145, 147 -> 149` 表示用 145 和 147 的文本识别记录，按钮 149 的名称单填在 `button` 中。提示不复述页面文字、不指定目标、不触发输入。模型需要自己判断当前操作是否适用。自定义启动命令和 Live 限定窗口模式不会收到这条提示。
- **窗口范围**。默认拒绝跨窗口点击。macOS 有时会把系统共享指示器也列为子窗口。只有目录完整、焦点属于当前主窗口、子窗口归属明确且非模态、原生签名和采集范围都符合时，才会排除这块系统界面。采样和派发前复核都要满足条件。业务弹窗和身份不明的窗口仍会阻止点击。

```mermaid
flowchart LR
    A[同一行匹配稳定字段] --> B[按钮稳定启用]
    B --> C[读取新树复核记录和按钮]
    C -->|唯一匹配| D[按新树的按钮引用点击一次]
    C -->|归属不明| E[不派发并报告原因]
    D --> F[核对回执与实际文件]
```

1. SDK 读取窗口辅助功能树，按同一记录精确匹配字段和按钮。对普通分组和容器，还要求指定字段与按钮在同一横行。独立链接的标题可以标识这一行，按钮内部的文字不能充当记录字段。表格同时提供行和列时，优先使用明确枚举的行，避免重复计算同一单元格。
2. 至少两次不同的观察都确认可用，前后相隔至少 100 毫秒。每次读完最多主动等 150 毫秒。若超过 2 秒未发起下一次读取，重新计时。读取控件树本身可能超过 2 秒，耗时计入总预算。超时返回的结果不能用于点击。
3. 点击前再读一次。记录重排时按新树找到按钮，将其原生标识映射到同一帧的元素引用。存在其他未排除的窗口范围、重复记录、字段不全、按钮已禁用或复核失败时不派发。超时抛出 `TimeoutError`。点击仍走 `app.element(ref, window=...).click()`，保留原有取消、权限、窗口检查和回执。
4. 核对 `result.observation` 和实际产物。可能已派发时不能盲目重试。最后一次复核与应用处理输入之间仍有间隔，应用在此时复用同一控件仍可能导致误点。

只想观察时使用 `app.wait_for_button(labels=["D17"], button="下载", window=window_ref)`。等价入口 `computer_use.visual.tracking.wait_for(app, ...)` 同样返回 `Observation`，不会点击。等待阶段只向 MCP 交付最后一次通过检查的读树结果。若首帧还承担上一步输入的回执，这一帧会立即返回并保留对应关系。点击后的结果另行返回。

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

## 6. 真实应用复测

### 实验分支上的 Jupyter 和 Grafana

**模型在 3 次 P1 运行中都调用了 SDK 方法，也都获得目标点击回执。其中 2 次能把业务结果归给该方法，另 1 次在普通点击后才看到结果。** Grafana 的模型请求从 16 次降到 5 次。Jupyter 第一组原 SDK 更快，第二组 P1 完成了操作却没能按时回复。建议用于需要等待或容易混淆的行按钮，普通控件保留直接点击。

![实验分支原生 SDK 同题结果](assets/cross-frame-sdk-latest.png)

对照 `experimental@ff124a9` 和 P1 `4b357ee`，均由独立 Agent、在线 `deepseek-flash` 和原生 macOS SDK 操作同一类隔离测试窗口。用户只说业务目标。两组均有单窗口限制和 145 秒上限，模型自行选择操作。点击回执包含刷新、切页等辅助操作。星号表示 Agent 达到运行上限，表中记录实际停止时间。任务一列按业务结果判断。

- **Grafana**　只切换一次到 `East Forecast`。原 SDK 组有 4 次实验授权检查拒绝，两次包含读图的工具调用都耗尽观察预算，合计 90.953 秒。在 140.837 秒收到目标回执，145 秒时核验被取消，未回复用户。P1 组选中组织名和同一行的按钮，38.334 秒收到回执，43.669 秒返回，含一次后续脚本报错。两组服务端均只收到一次切换请求，返回成功，目标行均为 `Current`。模型请求从 16 次降到 5 次。图片耗时和报错都影响差距，不能按两组总耗时计算加速倍数。
- **Jupyter 第一组**　用户要保留文件，只关掉 `East-November.ipynb` 的内核。原 SDK 直接点击后刷新，54.187 秒看到正确列表。P1 第一次点击前引用失效，未派发。重新选中后，65.830 秒收到定向回执。刷新仍有三个内核，模型改用普通点击，119.790 秒才看到正确的两个。两个实际点击的窗口、坐标和派发路径相同，无法把效果归给 P1。结束时另有无标题窗口，独立取证程序拒绝补抓。此处以任务中的三次列表记录和服务端会话、文件清单核实。
- **Jupyter 第二组**　原 SDK 组连续生成含 JavaScript 写法的脚本，31 次语法错误，达到 40 轮上限，未派发点击。P1 组从任务开始计时，22.503 秒时 Jupyter 已记录内核关闭，25.099 秒收到目标回执，早于下一次切页请求。服务端只剩指定保留的两个内核，三个文件都在。两次包含读图的调用耗时 59.849 秒，模型又在文件和运行列表间多次核验，145 秒到限仍未回复。只有第二组两侧额外采集了服务日志时间。

SDK 读图在准备阶段出现超时。新基线使用原生控件树和同一测试标签页的只读截图独立取证，未把截图交给模型。7 次准备失败均发生在模型启动前。各组保留全部进入 Agent 的试次。

### 旧基线上的三项任务与八次正式运行

原 SDK `183524e` 每个任务 1 次，SDK 单入口版本 `33f3e50` 在 Jupyter、Grafana 各 2 次，在 Chrome 1 次。旧版 `947eac6` 的三项真实应用实验中，由组合方法实际点击的是 1/3。这里任务权重不同，按应用分别看更有意义。

![相同用户指令下的八次原生验收](assets/cross-frame-sdk-adoption.png)

- **Jupyter**。只关掉 `East-November.ipynb` 的内核。原 SDK 第一次尝试后仍有三个内核，第二次尝试后，60.034 秒首次读到正确的两条记录。P1 两次都用文件名定位同一行的「关闭」，三次读树后点击一次目标，分别在 52.229 和 52.419 秒看到正确列表。服务端均只剩另两个内核，三份文件都保留。后续刷新和切换页面也计入整题耗时。
- **Grafana**。只切换一次到 `East Forecast`。第一次模型写对了参数，但同段脚本用动态属性读取，被两组共用的实验权限检查在执行前拦下。第二次模型把页面标题 `Organizations` 加到字段里，等了 30 秒也匹配不到。两次都改用普通点击，服务端各记录一次成功切换，控件树也显示目标为 `Current`。两次都不计入 P1 执行成功。
- **Chrome 下载页**。只移除 `East-November.csv` 的记录，保留文件。两组均余另外两条记录，三份文件哈希一致。两组模型都生成过等待循环。P1 在下载完成后才进入 SDK 方法，不能把下载等待时间计为方法收益。模型调用少了 2 次，全程多了 2.325 秒。

共 5 次 P1 任务，模型都写了调用，4 次进入 SDK 采样，3 次由该方法完成点击。3 次环境准备失败发生在模型启动前，未计入任务。仅测了 macOS 上隔离浏览器中的三个产品，未验证其他平台。

## 7. 受控报表应用对照（历史版本 57f5f41）

独立 Agent 通过普通桌面 MCP 操作一款本地 AppKit 报表样例。输入同一条自然指令，在线模型自主选择工具和参数。原 SDK 和 P1 都只授权目标窗口。页面按 2.5、4.9、15.1 秒分批完成，完成的记录移到首行。验收端不代写等待脚本。核对两次定向派发、应用收到的操作、唯一 CSV 的内容和独立读取的最终窗口。

![原 SDK 与 P1 的原生报表对照](assets/cross-frame-results.png)

原 SDK 与报表实验版本 `57f5f41` 各有 3 次测试，均只下载一份正确文件，且只派发开始和下载两次操作。P1 三次均由模型主动选择组合工具完成下载。整题耗时中位数从 45.622 秒降到 38.332 秒，目标就绪至下载从 11.593 秒降到 2.834 秒。

模型传入 D17、华东、11 月月报和「下载」。没有误用在独立的开始按钮上。业务结果由窗口、操作回执和 CSV 独立核验。

三次组合调用分别读取 21、24、23 次，每次都在最后一帧重新绑定按钮 26，只交付就绪树和写后观察，每次共 1,196 个 MCP 文本字符。代价是整题 SDK 读取中位数从 10 次增至 25 次。第 2 次在启动阶段出现 6 次脚本语法错误，保留在统计中。两组都下载正确。此次收益主要体现在目标就绪后更早点击、模型往返更少。单个受控应用、每组三次，无法推断跨应用成功率或普遍加速比例。

请求和回传量均按整题中位数统计。模型请求与 MCP 调用原 SDK 为 12 / 11，P1 为 6 / 5，MCP 文本为 13,646 和 4,071 个字符。报表实验版本每次附加用法提示另有 377 个字符。未计工具描述、图片和重复历史，不能推算计费。

原版与各次迭代分时执行，系统负载、模型选择和网络会影响时延。未测量拖动纠偏的任务收益。

## 8. 真实应用同题对照（历史版本 947eac6）

同一台 Mac、在线 deepseek-flash、独立 Agent，原 SDK `183524e` 和 P1 `947eac6` 对每个任务各执行一次。两组都可使用普通 SDK。窗口限定在隔离的 Chrome for Testing，使用真实产品和临时数据。测试程序准备数据和核对结果，Agent 自行选择操作路径。

![三款应用的任务结果、模型请求、SDK 读取和操作方式](assets/cross-frame-real-apps.png)

- **Chrome 下载页**。等 East-November.csv 完成，只移除这一条记录并保留文件。原模型自行编写轮询。P1 组通过 Python 调用 `app.click_when_ready`，内部读树 9 次。两组都只点了一次，页面均余两行，三份文件内容校验一致。验收只覆盖当前下载页，取样时历史数据库仍有三条记录。
- **Jupyter**。只停 East-November 的内核，保留全部文件和另外两个内核。原 SDK 误停 East-October。P1 组从目标文件进入 Kernel 菜单，经服务端核对正确。模型走了普通操作，不能据此判断新方法的收益。
- **Grafana**。把当前组织切到 East Forecast。两组服务端各记录一次切换，均为目标组织，HTTP 200。P1 同时读到主窗口和系统子窗口，在点击前停止。模型随后用普通坐标点击切换，另点一次并滚动核实。全程从 45.2 秒增至 95.9 秒，包含回退和核实时间。

这一历史版本同时提供独立工具和 SDK 方法。三组任务接入后均完成。只有 Chrome 的目标动作由组合方法执行，模型通过 Python 调用，三组都未直接选择同名结构化工具。建议优先用于同一窗口里有稳定字段、需要等待的列表。单次实测不能证明普遍提速。这三款产品都在 Chrome 窗口内，未覆盖其他原生应用或操作系统。

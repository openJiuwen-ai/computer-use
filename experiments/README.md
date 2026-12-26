<!-- SPDX-License-Identifier: Apache-2.0 -->

# 后台语义观察实验

使用本分支的 SDK 和对应平台驱动，在仓库根目录执行
`uv run python -m experiments.observation_feed "应用名称"`。请替换为已运行应用的名称。
命令行记录版本、触发原因、文本长度和读取毫秒数。按 Ctrl+C 停止。

```python
from experiments.observation_feed import ObservationFeed

def observe(app_name):
    with ObservationFeed(app_name, refresh=1.0) as feed:
        for snapshot in feed.subscribe():
            print(snapshot.version, snapshot.reason, snapshot.events)
```

## 与 [PR #142](https://gitcode.com/openJiuwen/computer-use/pull/142) 的衔接

沿用 #142 的写后观察策略和 Chrome 整窗树精简逻辑。新增的局部确认发生在常规整窗读取之前。
例如，点击计数器按钮后，如果能从原生事件唯一定位发生变化的值控件，并确认窗口及控件绑定仍有效，
就只读取该控件，并在结果中标明其他内容未经检查。若事件涉及多个值控件、窗口结构变化或来源不明，
则交回原有观察流程，继续复用树缓存、新鲜度判断和增量交付。

Windows 沿用 #142 的结果类型选择。元素点击默认走树观察，坐标点击保留图像反馈。
局部确认不会用文本替代请求的图像，也不会额外启动一次整窗预取。

独立操作可使用 `observe=False` 跳过本次写后观察，已运行的后台观察仍会继续。
需要确认结果时，符合条件的操作先尝试局部读取，证据不足时走常规观察。显式请求的图像会保留。

后台采样可以更新新鲜度信息，但不会推进文本交付基线。SDK 默认文本输出使用自己的重复观察折叠和增量逻辑。
MCP 按实际选中并交付的内容计算增量，避免 SDK 提前把未展示的树当成已交付。

## 在多步脚本中等待界面变化

对按名称绑定的应用，使用一个观察上下文覆盖整段脚本。以下示例假设应用已打开。

```python
app = computer.app("RelayDesk")
with app.observe() as updates:
    state = updates.wait_until("就绪", timeout=10)
    if "目的地：杭州" in state.text and state.text.count("button 分配东线") == 1:
        app.element("分配东线").click(observe=False)
        updates.wait_until("已分拨", timeout=10)
app.read(view="tree")
```

`wait_until` 匹配无障碍树中的字面文本，不保证控件可点击。
脚本在执行会话内串行等待原生事件、读取和点击。匹配时直接返回本次读取的观察及其元素引用。
普通读取复用 Tree Cache，Freshness 使用同次采集的令牌判断变化，定时兜底强制重新采集。
脚本等待期间无需额外的观察会话。脚本执行其他操作时不会并发读树。
中间快照不自动发给模型，需要展示时显式调用 `app.read()`。
超时抛出 `TimeoutError`，在途原生读取和退出清理可能延迟异常返回。
出现意外窗口、目标不唯一或结果不确定时停止，不要重试写入。
退出 `with` 时结束脚本观察，应用会话仍由调用方管理。可用 `app.observe(refresh=2)` 调整定时兜底间隔。

### 自动定位事件来源

在同一会话内，`updates.wait_until("就绪")` 首次读取窗口，后续优先检查原生事件指向的已观察控件。
匹配结果可能只包含该控件的子树。需要核对兄弟控件、弹窗或唯一性时，显式读取完整窗口。
多来源、结构变化、控件失效或局部未命中时重新读取窗口。显式指定元素时仍严格限制在该元素内。

需要持续接收局部结果时，使用以下独立订阅。

```python
with ObservationFeed.regions(app_name, refresh=5) as feed:
    for sample in feed.subscribe():
        if sample.reason == "subtree":
            handle_region(sample.text)
        else:
            replace_snapshot(sample.text)
```

普通 `ObservationFeed` 保持完整快照语义。区域订阅使用相同的 latest 模式，慢消费者可能跳过更新。
局部消息不作为完整快照或 Patch 基线。连续读取使用事件返回的下一代令牌，定期强制刷新完整窗口。
Windows 使用 UIA 缓存的 RuntimeId，macOS 使用 AXUIElement，Linux 使用 AT-SPI 对象键。
驱动返回本会话的不透明节点引用。没有来源信息的旧驱动继续走窗口读取路径。
请配套构建 SDK 与原生驱动。在交互式 Windows 桌面运行
`uv run python tests/manual/windows_observation_regions.py`，检查 WinForms 连续局部更新。

### 只等待已知控件

首次观察后绑定目标，例如在 Chrome 设置页中确认搜索框的值。

```python
field = app.element("Search settings")
with app.observe() as updates:
    field.type_text("cookies", replace=True)
    result = updates.wait_until("Value: cookies", element=field, timeout=2)
```

传入同一 App 的元素后，等待复用 Element.read 的子树读取和事件等待机制。
事件不可用时会定时重读子树。目标失效时让调用者重新观察并绑定，不按同名控件自动替换。
输入框的值只能确认输入已生效。要判断结果是否就绪，应等待结果容器或重新观察窗口。

## 观察方式

- 通过 SDK 读取完整文本快照。收到事件立即重读，可用 `event_delay_ms` 延迟刷新。
- macOS 通过 `nativeAppChangeEvents` 跟踪应用级 AX 通知，首次读取后建立基线。
- Windows UIA 和 Linux AT-SPI 通过 `nativeReadEvents` 跟踪窗口级变化。
  SDK 使用本次读树的窗口绑定和变更令牌发起 `readChange`，无需额外读取目录。
  一次读取涉及多个窗口时只等待最后一个提供令牌的窗口。
  Linux 按已保留的对象引用筛选事件，未收录的对象变化由定时读取兜底。
- 驱动没有声明事件能力、缺少有效令牌或通知不可用时，按 `refresh` 秒定时读取。
  等待预算不足时，旧快照不再被判定为新鲜，本轮转为定时刷新。
  默认间隔为 5 秒，从上一次读取结束算起。阻塞中的读取会推迟后续刷新。
- `latest(max_age=1)` 按采集起点过滤。`wait(after=version, timeout=2)` 等待后续版本。
  `wait` 超时抛出 `TimeoutError`，观察器正常关闭时返回 `None`。新版本代表重新采样，慢消费者可能跳过中间变化。
- 每个观察器使用独立 SDK 会话。执行操作时需在执行会话重新定位目标。
  驱动返回的部分观察仍可能包含权限不足等提示，调用方应检查结果。

## 树缓存与重复观察

可在启动观察进程时显式启用缓存、重复折叠及事件驱动的提前返回。

```sh
COMPUTER_USE_TREE_CACHE=1 COMPUTER_USE_DELIVERY_GATE=1 COMPUTER_USE_TREE_FRESHNESS=1 \
  uv run python -m experiments.observation_feed "应用名称"
```

首次读取和定时兜底请求完整树。普通事件刷新允许复用同一会话内的观察结果。
确认没有变化并提前返回时，后台保留上一份完整快照，不把摘要发布为新版本。
完整交付仍允许 Tree Cache 命中，不能根据 SDK 调用次数推断原生采集次数。

## 增量交付

独立点击使用 `observe=False` 时跳过本次自动写后观察和帧预热，已运行的后台观察仍可继续采样。
SDK 默认文本输出使用自己的重复折叠和补丁基线。MCP 由宿主选择、压缩并跟踪实际交付的内容。
后台内部读取可更新事件状态和树缓存，但不会推进 SDK 文本基线。

每个观察会话和模型上下文使用独立的 `DeltaCursor`。后台一直保留完整快照。
只在准备向模型发送时，对比当前快照与该消费者上次确认的快照。

```python
from experiments.observation_feed import DeltaCursor, ObservationFeed

def deliver(app_name, send_and_retain):
    cursor = DeltaCursor()
    with ObservationFeed(app_name) as feed:
        for sample in feed.subscribe():
            payload = cursor.prepare(sample)
            if payload.mode == "unchanged":
                continue
            if send_and_retain(payload.text):
                cursor.acknowledge(payload)
```

`send_and_retain` 仅在消息已进入后续请求保留的上下文时返回真。
失败或跳过的版本不会推进基线。模型历史被清空、裁剪掉基线或会话重建后，
调用 `cursor.reset()` 以重新发送全量树。无状态请求直接使用 `sample.text`。

复用 SDK 的重复观察折叠与 Patch 规则。窗口切换、基线过期、变化超过上一版元素数的 40%、超过 12 项或补丁不够短时发送全量。
设置 `COMPUTER_USE_DELIVERY_PATCH=0` 可禁用补丁，
设置 `COMPUTER_USE_DELIVERY_GATE=0` 可禁用重复折叠。

## 可选窗口适配器

默认跟随 SDK 选择的应用。可传入 `window_provider`，该工厂接收应用名，返回上下文管理器。
进入上下文后得到一个无参查询函数，返回空元组或依次包含应用名、进程 ID、窗口 ID、宽、高的元组。
窗口变化时丢弃旧窗口的在途结果，窗口消失时发布空的 `no_window` 快照。

macOS 源码环境可选用 `from os_adapter.macos.observation_windows import owners`，
并传入 `ObservationFeed(app_name, window_provider=owners)`。此适配器需要 Swift，
按根进程及其后代的最大可见普通窗口选择所属应用。SDK 按应用名读取，无法保证精确绑定同名窗口。

## 自动化测试

`uv run pytest experiments/test_observation_feed.py tests/unit_tests/test_tree_freshness_watch.py`


## 动作后的局部优先观察

在脚本内对已绑定的输入框执行 `field.type_text(text, replace=True)` 后，如果驱动已验证写入、
原本请求树观察、应用只有一个稳定的前台窗口，自动观察优先返回输入框子树。设置
`COMPUTER_USE_LOCAL_POSTWRITE=0` 可恢复原有路径。返回的局部结果标为 `partial`。
只在同一执行会话、同一次写入、同一控件且新鲜度检查通过时复用
`updates.wait_until(..., element=field)` 的采集。独立后台订阅的引用不会跨会话传递。

没有可复用采集时，执行端重新读取目标子树，并核对焦点、完整字段值和窗口目录。
对于复选框和开关的单次左键点击，执行端从原有观察获取操作前状态。只有同一窗口、同一控件、
角色一致、启用且非忙、勾选状态明确地从开变关或从关变开时，才接受局部结果。点击回执仍保留驱动原始状态。
普通按钮单击后，若原生事件能唯一定位到已编号的文本框或静态文本，且焦点事件仅指向所点击的按钮，
则读取该控件并验证名称和类型保持一致、值发生变化。macOS 将同一文本框和已知祖先网页容器的数值通知合并。
Windows 从操作前 UIA 窗口树的 changeToken 继续观察，分别解析获得焦点的控件和 Value/Text 事件来源。
仅对树中已绑定的定向操作尝试局部反馈，保留原有前台保护。普通按钮缺少有效订阅或稳定来源时回退到 Windows 窗口树。坐标点击保留图像反馈。
多个字段变化、来源不明、读取期间再次变化都回退到原观察流程。仅焦点变化不能证明按钮产生了预期效果。
混合状态、右键、双击、追加输入、显式图像观察和显式窗口读取仍沿用原流程。
发现弹窗、窗口切换、值不符或控件失效时恢复原观察路径，不重放动作。局部结果无法排除页面内其他区域发生变化。
如果下一步依赖结果列表或其他区域，请显式观察该区域或窗口。字段值无法证明这些区域已经更新。

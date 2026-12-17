# 图文观察、视觉编号和坐标交付

[下一阶段路线 E1、E3](next-stage-roadmap.md) 的验收对象是调用方收到的图、文字以及用它们完成的下一次输入。旧路径在发布观察之后才给 Python 返回值加编号，MCP 可能已经保存了无标记的旧对象。现在在[登记观察](../../computer_use_engine/interaction/read/views/publication.py)前完成视觉补充，随后由宿主把最终显示的图和文档绑定在同一个对象上。

## 何时请求 OCR

| 请求 | 采集与交付 |
| --- | --- |
| `view="tree"`，或默认的 `visual="never"` | 不请求 OCR。只读树不为识别补图 |
| `view="image", visual="auto"` | 只取图。调用方省略树，不能据此判断树缺失 |
| macOS 和 Windows 应用或指定窗口的 `both + auto` | 同一次观察中先取得该成员的树，按[原始控件事实](../../computer_use_engine/interaction/read/accessibility/src/publication/loading.rs)决定在这次窗口截图请求中是否附带识别。去掉额外的整次树预读 |
| 其他平台或无原生连接的 `both + auto` | 保留现有树探查和成员选择 |
| 含图且 `visual="always"` | 请求识别。显示新增的视觉区域，或明确说明提供者不可用、识别失败、无文字、已有同名可见信息等情况 |

`menu_path` 仅接受树读取，不请求图或 OCR。应用内某个文档有正文时，同一观察中的独立画布仍可能缺少可读内容。每个成员单独判断，避免用一个窗口的正文盖过另一个窗口的缺口。单次观察仍允许原有的有界几何恢复和附窗采集。即使有多个成员，也只使用各自的当前帧做 OCR。决策会排除窗口标题、系统窗口按钮和帮助描述。不完整的树、缺失的树和绘制区域都可能需要 OCR。正文或足够多的内容标签可以免除这笔开销。这是补充信息的启发式判断。窗口有正文仍可能包含额外画布，调用方可以显式选择 `always`。

Windows 原来的预读也会发布给宿主，可能提前推进差异基线，甚至占用本次图像的交付空间。改为按窗口判断后，UIA 中无名、不可聚焦且没有独立操作的叶图片，只有在按钮或标签页边界内，或在窗口同名标题旁且提供者明确声明既非控件也非内容时，才按图标处理，不单独触发识别。几何不明、越界、无名大图仍可请求识别。图片及其关系仍保留。

Windows 的旧探查在整个渲染文本中搜索桥接窗格名称，容易被正文或标签中的字样误导。保留桥接内容不充分时的识别机会，改用原始 UIA `ControlType.Pane` 和精确 `Name=Chrome Legacy Window` 共同判定。窗格旁有其他文档片段也可补充，普通正文、按钮文字和组名不会仅凭这个词触发。最终的采图请求仍以本次连接协商出的 `nativeVisualText` 为准。

[请求选项](../../computer_use_engine/session/capture_options.py)在退出或取消时清掉识别选择和展示回调。首次启动驱动时，连接的长期读任务会继承当时的上下文。只重置调用方的 ContextVar 令牌会让这些任务一直保留首次读取的 App 和图。

## 一次读取中的窗口目录

窗口已经确定、同一次原生操作明确要树和图，且 macOS 驱动声明 `nativeWindowCaptureCatalogueV1` 时，可以把[媒体窗口目录查询](../../os_adapter/macos/Sources/Capture/WindowCataloguePreparation.swift)与无障碍读取并行。只在该窗口已有共享流、使用独立采图服务且无需系统选择器时启动。查询只取得窗口元数据，不启动共享、不选主窗、不读像素。纯树、纯图、需要看树后再决定是否补图的写后观察以及独立隔离的读取继续使用原路径。

取图时重新读取当前系统窗口。原进程实例、窗口编号、所有者、位置和大小、层级、屏上状态与标题仍然相符时，首个取图尝试可以用这份目录。目录项缺失、几何变化或需要重试时，按原路径重新查询。若用户拒绝、停止共享或权限失效，直接报告本次拒绝。取图前仍未完成的目录查询受取图收集截止时间限制，保留交付所需的时间。取消或结束读取会撤销未使用的准备。窗口身份和图像的交付检查仍由本次取图负责。

诊断中 `window_catalogue_preparation.received` 表示取到了对应的元数据，`used` 表示通过上述检查并转交给取图阶段。`captureEnumeration` 计入取图当时仍需等待的时间，`window.catalogue` 是媒体服务处理整项查询的耗时。两者可能重叠，不应相加。评估整轮时分别核对实收图片摘要、编号表、OCR 新任务与等待状态。

## 何时确认停止共享

[窗口、预览和临时可见性流](../../os_adapter/macos/Sources/Capture/ScreenCaptureReply.swift)按具体流对象管理。超时或取消只结束这次等待。系统后来确认启动时仍须停止原流，首次停止失败要保留给清理阶段重试。尚未确认的启动不能提前回报清理完成。用户明确停止共享时，即使首帧等待已结束，也要通知所属会话。旧订阅的回调不能清理新流。

[Apple 对 `-3808` 的说明](https://developer.apple.com/documentation/screencapturekit/scstreamerror/code/attempttostopstreamstate.md)只描述停止当时的状态。原生持有方仅在已确认启动的同一流上，将 `SCStreamErrorDomain` 的这个停止回复用于确认退役。跨进程仍须收到[对应订阅的回执](../../os_adapter/macos/Sources/Capture/PasteCaptureService.swift)。

macOS 15.2 的 `witnessStreamStop46` 在提交启动后 6.94 毫秒收到提前停止的 `-3808`，到 23.07 毫秒才启动成功。`witnessStreamWatch47` 中，6 条活动流在窗口重绘 21 次时交付 41 帧，确认停止后再重绘 23 次，收到 0 帧。该实验未复现已启动流首次正常停止就返回此错误的情形。[可控回调测试](../../os_adapter/macos/Tests/LateCaptureReplyTests.swift)另行验证停止失败、委托顺序与同窗新订阅。

## 识别复用和失效

[NativeCapture](../../os_adapter/macos/Sources/Capture/NativeCapture.swift) 每次重新截图，产生新的 capture ID 和原生映射。[CaptureOCR.Reader](../../os_adapter/macos/Sources/Capture/CaptureOCR.swift) 属于单个原生会话，在固定识别配置下保留最近一个任务或结果。交替读取两扇窗口时，原先每次切回都要重新识别同一画面。现在还可保留另一个系统窗口的一份成功结果。实例、根窗口、surface、系统窗口编号、原生窗口矩形、PNG 宽高和完整 PNG 字节的 SHA-256 必须全部一致。移动窗口即使画面没变也重新识别。不同编码的相同画面也允许未命中。

- 同键有进行中的任务时，可以共用一次识别，各调用分别等待。每个会话在后台串行解码并核对摘要。加入已有任务的调用在等待之前释放自己的临时 PNG 副本。Vision 独占另一条串行队列，不阻塞新帧核对。
- 每个识别器首次提交的任务默认最多等待 1,600 ms，后续任务为 800 ms。合并到同一任务的调用共享该任务的等待上限。每个调用仍受自己的采集截止时间限制，显式设置的预算优先。预算不足或等待超时保留可用截图与原因。超时本身不会被复用。迟到的成功结果在仍为最近任务时，可供下一张经核对的完全相同帧使用。
- 只有完整或部分成功的识别结果能命中缓存。取消单个等待者不会中止其他调用。没有其他有效等待者或先前已接受的请求时，取消会撤销该任务的复用资格。已在执行的系统识别可能继续完成。
- 额外一项仅限未过期、已有调用接受任务且识别成功的其他窗口。新任务替换同一系统窗口的旧版本，不保留多份待识别的像素。每项默认闲置 10 秒后清除，从首次提交开始计时。成功取到结果才更新该项截止时间，取消、失败、超时和读取其他窗口不会延长。每个会话至多有一个过期定时器。队列弱持有尚未开始的像素，替换旧等待任务能释放其输入。识别完成后只保留文字、矩形、状态和提供者证据。会话结束后不跨进程恢复。
- 仅在双方协商了 `nativeVisualTextConfidence` 时发送 [Vision 的候选置信度](https://developer.apple.com/documentation/vision/vnrecognizedtext/confidence)。旧驱动没有分数时用 `None`，不伪造满分。没有 `nativeVisualText` 能力时不向驱动发送识别参数。

诊断记录各次请求，按以下字段区分等待原因。

- `ocrRecognition` 统计新提交的任务，`ocrInitialRecognition` 标识本会话的首次提交。`ocrJoined` 表示加入已有任务，`ocrReuse` 表示复用成功结果。被替换的排队任务可能未实际调用 Vision。
- `captureOCRPrepare` 包括解码、核对和选取任务。`captureOCRQueue` 是新任务的排队时间。`ocrVisionStarted` 表示任务已进入 Vision 调用阶段，`captureOCRVision` 记录 `perform` 的实际完成耗时。请求先超时时，诊断可能在该调用结束前关闭。无法单独量出模型加载耗时。
- `ocrTimeout` 表示等待超时，其中仍未开始执行的任务另计入 `ocrQueueTimeout`。`ocrBudgetExhausted` 表示没有剩余的采集预算。`captureOCR` 包含等待，不能与子阶段或外层截图时长相加。

### 首次识别与重复帧

macOS 虚拟机的 `n36trace` 在 9 个独立会话中各做 6 次指定窗口读取，`auto`、`always`、`never` 各两次。54 次均交付图片，未观察到前台切换。22 次未请求识别，1 次加入进行中的任务，其余按是否新建任务分别统计。

| 原生识别路径 | 次数 | 等待超时 | `captureOCR` 中位数 |
| --- | ---: | ---: | ---: |
| 本会话首次提交 | 9 | 8 | 803 毫秒 |
| 后续新任务 | 3 | 1 | 465 毫秒 |
| 相同帧命中结果 | 19 | 0 | 0.33 毫秒 |

含迟到回调的独立计时显示，首次任务进入 Vision 的 `perform` 前中位耗时 6 毫秒，`perform` 本身为 1,069 毫秒。各阶段分别取中位数。9 次超时均交付图片，未发布编号。不能用同帧后续命中推断新图首读已获得文字，也不能把识别等待当作整次操作耗时。

## 识别失败时如何查看原因

`auto` 没有可用编号时，`observation.visual` 仍为 `None`。这可能是没有必要识别、没有新增文字，也可能是识别失败。已请求识别且提供者明确返回 `unavailable` 时，MCP 在图注说明原因。Python 可用 `observation.read_details()` 查看同帧的 `Captured image metadata` 记录。多页时将 `page.next` 作为下次的 `cursor` 读取后续内容，直到它为 `None`。交付画布的 `canvas.visualText` 包含状态和提供者给出的 `reason`，各窗口的原始证据在 `captures` 中。此操作读取已保存的详情，不重新截图或识别。在 `always` 模式下取得截图但没有编号时，仍会给出空表和 `observation.visual.detail`。

`VisualIndex.source` 和图例使用实际报告的 OCR 来源。提供者明确报告超时、无文字或文字已被展示树覆盖时，空表仍带有该提供者名称。驱动没有识别能力或截图未附识别证据时，空表显示 `source=unavailable`。这是交付给调用方的空表标记。原生图像协议仍只接受 Windows OCR 和 macOS Vision，Linux 的 `nativeCapturedText` 表示可读取无障碍文本。

## 哪些文字可以省略

[视觉索引](../../computer_use_engine/visual/index.py)依据本次截图和本次展示的树重建。macOS 先将识别框按顶边从上到下排列。距该行最高顶边不超过整图高度 1% 的框归入同一行，再按左边界排序。固定行的起点可避免相邻框逐个接近却跨行时，编号随识别器的枚举顺序改变。原生结果最多含 64 行、每行 256 个 UTF-16 单元，总计最多 8192 个单元。截断和部分覆盖会明确标出。

1. [原生投影](../../computer_use_engine/interaction/read/accessibility/src/publication/view.rs)只返回当前 OCR 候选中能在已展示树里找到的名称或短控件值。保留大小写、数字、标点和单词边界。标题、长正文、帮助文字或子串相同不能证明控件重复。与本窗标题完全相同且唯一的首行，只有靠近图上沿才按重复标题处理。
2. 树中明确隐藏的分支、已知滚出窗口或滚动视口的节点不用于消除当前可见的 OCR。同帧同窗、坐标单位可比且 OCR 标签唯一时，叶节点的几何范围若与该文字框完全不相交，保留这块单独的文字或图标。容器名称可能来自区域外的标题，部分相交或坐标未知也不单凭几何否定匹配。[Windows UIA 的 IsOffscreen](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.automationelement.automationelementinformation.isoffscreen?view=windowsdesktop-10.0) 描述滚出或折叠，其他应用盖住窗口不会改变该值。此处只影响视觉去重。
3. 一条 AX 名称无法区分两块同名区域时保留两块。多窗合图只按能确认的来源成员匹配。同名跨窗或来源不明时保留区域，避免拿另一窗的树消除当前目标。合图采用该成员保留的原始识别框，再转换到成员声明的坐标系。分窗排列和缩放时不从画布反推边缘。若某个同名框已被遮盖，仅按名称无法确认留下的是哪一处，保留可见区域。
4. [合成器](../../computer_use_engine/interaction/read/acquisition/images/composite/visual_text.py)按实际绘制次序投影文字框。新区域的中心须由该层绘制。后层只要在旧文字框内画了非透明像素，旧区域就会退出编号。这个保守规则可能省去只被挡住一角的文字。无法确认当前映射的历史单图仍显示原图和识别文案，不生成可操作编号。

窗口内静态文字换行时，逐行比较会重复列出一整段已交付的正文。在源图、窗口和坐标映射一致时，可以将对应区域内各行的中心投影到同一可见静态文本节点。只有不同排、每行唯一、按原顺序完整拼回该值，且展示计划保留全文和节点编号，才省去这些行。显示层复用原来的字段证据，无须提前渲染整棵树。跨区穿插的图标、姓名、独立按钮、局部匹配和裁剪区域保留。复用 OCR 的新帧也要按本次树重新核对。

`auto` 判定已覆盖的文字也会从图注移除。已注册的图片和显式 `bytes()` 别名在交付时查询同一份最终元数据。`always` 仍可通过原图查到识别证据。正文确实交付了对应编号表或空表报告后，MCP 才能省去重复的矩形清单。只交付图片、展示超时、正文延后或绘制标记失败时，图注保留 OCR 文案。

多窗口合图仍至多交付 64 行、8192 个 UTF-16 单元。先截断再抵扣容易让第一扇窗口里大量重复的控件名称占满名额，挤掉下一扇窗口的可见文字。合图超过上限时，本次请求暂存已通过遮挡和范围检查的剩余文字、位置与置信度。只有原图对象能提供这些候选。最终按确实交付的 AX 内容抵扣，再依原顺序使用剩余额度。所有名额都已被独立控件使用时，后窗可能仍没有编号。原图元数据、图注和识别经过的原始成员均不变。调用退出或取消时清除候选，历史记录和图片副本不能让它们重新生效。

## 用哪张图操作

| 数据 | 坐标与作用 |
| --- | --- |
| `observation.source_screenshot` | 未标记的源 PNG。合成时是原始合成画布 |
| `observation.visual.elements` 的 `rect` 和 `center` | 源 PNG 像素，左上为原点。分数只说明提供者的识别判断 |
| `observation.screenshot` | 调用方实际使用的展示图。MCP 可以缩放并重绘编号。手工选点使用这张图的像素 |
| `app.element(VisualRef(n), window=w)` | 在该 App 最近一次同范围视觉表中解析数字，得到绑定具体帧的指针句柄 |

[补图和树的范围分别核对](../../tests/regression/test_merged_window_image_scope.py)。macOS 后补的固定窗口图在[原生交付前](../../os_adapter/macos/Sources/Capture/NativeCapture.swift)核对实例、原窗口和几何。新图有独立的捕获编号、目标一致、父级路径明确且拍摄期间未报告范围变化时，可采用这次固定采集的坐标。旧树目录有无无关子窗遗漏不影响该判断。若之后取得新目录，还须核对窗口和父级路径。仅更新树或复用同一捕获编号不能给历史截图增加坐标权限。

同一系统窗口下的多个无障碍成员可共用已确认的宿主图。每次刷新目录都会重新核对共用关系。关系结束后，仍在观察范围内且没有单独尝试过的成员可以获取自己的图片。

[拟合](../../interface_adapter/mcp/image_delivery.py)使用实际编码后的整数宽高，分别计算两轴的缩放。图像超过单图传输预算时先尝试无损重编码，若透明度全满可以省去多余通道。仍需缩小时，展示图按实际像素重新编码，原图保留原有颜色配置等元数据。2500 × 1000 的源图送出 2048 × 819 时，源点 (1250, 500) 对应交付点 (1024, 409.5)。[视觉句柄](../../computer_use_engine/client/targets.py)先核对源帧，再把中心投影为交付点。已有的图像输入管线用同一变换逆映射到原图，最后在实际绘制该像素的窗口内派发。含有编号的合成图必须保留这张画布，即使编号只能用文字列出。

**透明边缘。** 母窗和透明附窗可能只差一列像素。把宽 2,400 的图交付为 2,048 时，附窗编号中心的原始横坐标 55 曾回到 54.99999999999999，落入透明列，接收者随之变成母窗。[交付点换算](../../computer_use_engine/session/image_coordinates.py)只在按原公式回投时跨越原像素的轴上向正确一侧调整一个相邻浮点值。调用者直接给出的图像点仍按原坐标计算，原先穿过透明列的点应继续进入母窗。

在原图和 OCR 框可控的合成试验中，保留点、定向点击及显式窗口定位三处同时选对接收者的次数由 12/32 提高至 32/32。两版的源图、展示图摘要、当帧标记和重绘次数逐对相同。这组经过 SDK 和 MCP，写端为模拟接收者。另对 280,641 对尺寸的 2,297,896 个轴样点做数值复核，原先跨列或跨行的 34,401 个样点恢复原像素。见[含透明孔的合图](../../tests/regression/compatibility/test_mcp_app_image_alias_delivery.py)和[单轴边界](../../tests/unit_tests/test_visual_index.py)。

合成附窗时也要保住这个像素。把宽度从 100 放大至 114 时，左侧 19、宽 62 的文字框，中心应从第 50 列投到第 57 列。分别缩放起点和宽度后相加会得到第 56 列，恰好能落入相邻的透明孔。[合成时的投影](../../computer_use_engine/interaction/read/acquisition/images/composite/visual_text.py)先按源中心确定采样点。若加上窗口偏移后，交付框重新算出的中心跨过像素边缘，或右下边界超出图层，才在同一图层内按原中心修正框。紧挨边界且本就在第 56 列的中心仍落在第 56 列。对应的[合成回归](../../tests/regression/test_bounded_image_composition.py)同时检查来源窗口和坐标。

[判断图层是否绘制了该像素](../../computer_use_engine/session/interface_images.py)也必须与实际合成使用相同的缩放网格。透明边缘用单独的 1 × 1 浮点裁框重新采样，偶尔会把实际为 0 的透明度算成 1，反向也可能发生。现在先看该像素滤波范围内的透明度是否恒定，只有混合区域才按整层网格核对。在真实 SDK、MCP 与模拟写端的 16 个构造案例中，视觉目标全程归属正确由 8 → 16，直接展示点由 84/96 → 96/96。4096 × 2048 的混合边缘单层命中 CPU 中位数一轮约从 6 增至 34 毫秒。此处以与实际画面一致为先。见[双向透明边界回归](../../tests/regression/test_image_gesture_scope.py)。

[编号位置](../../computer_use_engine/visual/render.py)在交付像素范围内计算，在六个邻近位置中先减少对有编号区域及已绘编号的遮挡。重叠面积相同时，尽量避开已经由无障碍文字解释的 OCR 区域。缩放图也按原帧的文字框重新排布。极小图和密集列表中仍可能重叠，完整名称以同帧文字表为准。

同一输出中两张图像素相同时，后图可能多出 OCR 文字、范围或识别失败的原因。能够容纳这些证据时，MCP 更新说明。否则保留原图和动作回执，按剩余预算提供 `print_image(captured_image_N)` 续取提示。应使用提示给出的实际变量名。若连提示也放不下，新证据仍记为未交付，调用者需要重新请求相关观察。两份已有的识别结果不一致时分别交付。见[同图不同证据](../../tests/regression/compatibility/test_mcp_app_image_alias_delivery.py)和[极小预算](../../tests/regression/compatibility/test_mcp_output_preparation_budget.py)。

如果脚本事先知道目标，拿到结构化视觉表后可以在同一次调用里选中唯一的匹配。下面的例子在标签重名或缺失时会保留观察，不猜测点击对象。

```python
from computer_use import VisualRef

o = app.read(window=w, view="both", visual="auto")
matches = [item.ref for item in o.visual.elements if item.label == "Open record"] if o.visual else []
if len(matches) == 1:
    app.element(VisualRef(matches[0]), window=w).click()
```

[脚本内的视觉引用](../../computer_use_engine/session/visual_continuation.py)将返回表与原图按对象身份关联。它只为这张表中已解析的区域中心保留独立映射。选择前仍核对该像素实际所属窗口，透明附属窗不会替代下层文字的来源。普通坐标点继续使用已交付的画布。脚本正常结束、出错或取消时都会清除临时关联，复制的上下文也会同步失效。在脚本内另存的 `.target` 只有在[原图确实交付](../../computer_use_engine/session/images.py)后才能跨调用使用。上一张图像素相同也不能代替本次交付。显式全局输入复用 `.target` 时同样核对交付，按解析时已确定的成员和原图坐标定位。普通屏幕点与截图点沿用既有全局定位规则。

当选择需要模型看图决定时，在下一次调用中使用实收图上的对应编号。裸数字总是按当前表解释。同一 App 句柄重新读取会重排编号并使它的旧视觉句柄过期。另一个 App 句柄读取同一窗口时，原表继续使用[原图与交付映射](macos-refusal-recovery.md)，不会按新图重新定位。窗口结束和会话失效仍会终止原绑定。即便帧身份仍然相同，应用内部内容也可能在观察后换位。视觉句柄只保留当时的区域，不跟踪移动的文字，不提供键盘接收者。

## 重印、内存和验证

[展示记录](../../interface_adapter/mcp/image_presentation.py)由实际展示 PNG 的对象身份和校验摘要关联。复制相同像素、改图或裁剪不转移原图权限。重印旧图不覆盖更新的窗口映射。相同像素还须考虑窗口坐标范围、编号标签、OCR 文案及矩形。相同输出可合并，每个实际展示的源帧分别确认。只有交付完成的图才能作为新的坐标依据。

MCP 在已有脚本作用域中提供默认交付尺寸，大图通常只需在该尺寸绘制一次编号。若编码后仍超出单图字节预算，才从原图按新尺寸重绘。以实际交付尺寸确定输入映射。直接使用 SDK 时按原图尺寸绘制。转成 RGBA 后先释放解码出的原始像素，再为缩放分配缓冲区。MCP 绑定最终视图时释放标记草稿。持有公开视图不长期保存传输用 Base64 文本。重印时同一次执行内只恢复一次文本，继续复用同一份 PNG 和映射。释放最后一个视图后，弱关联和其显式字节别名一起失效。

同一 App 对象连续观察时，[绘制层](../../computer_use_engine/visual/render.py)只弱引用最近一次已标记的观察。源图种类、范围、完整 PNG 摘要、交付尺寸变换、编号及矩形、已被树解释的文字避让区域全部相同，才可复制上一张标记图。若原观察已经释放，或者复制后的摘要与原绘制结果不同，包括用户编辑和宿主再次缩放，仍按当前帧重新绘制。每次读取独立生成标签、图像对象和坐标映射。相同画面不会继承旧图的交付状态或输入权限。

[PNG 校验](../../computer_use_engine/protocol/png.py)按块解压，跨块检查行过滤器、总长度和压缩流结尾。用同一张 3840 × 2160 的合成 RGBA 图对照，单个 IDAT 时 `validate_png` 的 Python 临时分配峰值从 63.3 MiB 降至 0.91 MiB，分块编码结果接近。这里用 `tracemalloc` 只测校验阶段，不含源图、重采样、传输或 Vision 的内存。11,176 个离线输入与原实现的接受、拒绝和解压异常分类一致，包括 [CRC、跨块校验和及长度异常](../../tests/regression/test_rust_image_contract.py)。

| 检查 | 最小证据 |
| --- | --- |
| 单次读取、旧驱动和取消 | [采集范围](../../tests/unit_tests/test_visual_capture_scope.py) 与 [原生识别](../../os_adapter/macos/Tests/CaptureOCRTests.swift)覆盖持续读任务、相同帧、改变一位、窗口变化、过期、超时、加入和取消 |
| 标题与可见性 | [视觉索引](../../tests/unit_tests/test_visual_index.py)、[原生控件值](../../tests/unit_tests/test_native_read_delivery.py) 和 [跨平台投影](../../tests/regression/test_migrated_read_projection.py)核对重复值、标题同名正文、长标签和隐藏分支 |
| 交付与命中 | [合成图](../../tests/regression/test_bounded_image_composition.py)、[实际 MCP 图文](../../tests/regression/compatibility/test_mcp_app_image_alias_delivery.py) 与 [坐标变换](../../tests/regression/compatibility/test_mcp_image_delivery_coordinates.py)核对透明层、历史图、同图异注、失败降级、重印和坐标反变换 |

跨版本比较还须核对实收图片摘要、视觉表、应用回调、前台变化、整次耗时和进程内存峰值。窗口移动、轻微重绘和画布内容换位分别统计。

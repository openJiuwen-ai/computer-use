# 跨平台读取实现记录

[总览与进度](README.md) · [测量与复现](experiments.md) · [受控移动快照](mobile-snapshots.md)

2026-12-18。本轮从 `92d3c5eb4610653a3a7c67bd3c37705a6e36d65d` 加已有工作区修改开始。P0 冻结了该工作区的扩展、输入顺序和既有正文。本页说明本地实现，未将设备、盲测或发布状态从离线结果推断出来。文中源码短路径相对于 [Rust 读取引擎](../../../computer_use_engine/interaction/read/accessibility/src)。

## 1　一次调用的实际执行顺序

| 阶段 | 入口和数据 | 本阶段不能做的决定 |
|---|---|---|
| 1　统一事实 | [读取捕获](../../../computer_use_engine/interaction/read/accessibility/src/capture.rs) 以 `NodeId` 索引事实、[动作证据](../../../computer_use_engine/interaction/read/accessibility/src/facts/reports.rs)、[矩形和坐标状态](../../../computer_use_engine/interaction/read/accessibility/src/geometry.rs) | 不根据缺失动作、零面积或不可转换坐标取消目标 |
| 2　语义关系 | [原始来源索引](../../../computer_use_engine/interaction/read/accessibility/src/projection/sources.rs) 先登记原生方向、完整性、作用域、区域和成员。[投影](../../../computer_use_engine/interaction/read/accessibility/src/projection.rs) 另存展示归属 | 不把合并出的名字当成两对象同义的原始证据 |
| 3　几何分析 | [布局输入](../../../computer_use_engine/interaction/read/accessibility/src/geometric/inputs.rs) 读取轻量字段形态和行为，[布局计划](../../../computer_use_engine/interaction/read/accessibility/src/geometric.rs) 通过原始位置索引找回已并入成员。处理区域、视觉单元、重复结构、顺序和竞争 | 不读取完整 Atom、转义文字、命令措辞或编号宽度决定归属 |
| 4　信息取舍 | [显示需求](../../../computer_use_engine/interaction/read/accessibility/src/content.rs)、[控件内文字](../../../computer_use_engine/interaction/read/accessibility/src/content/captions.rs)、[集合](../../../computer_use_engine/interaction/read/accessibility/src/collections.rs)和[字段策略](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms/policy.rs) 记录主体、行内来源、上下文、列、字段与恢复需求 | 信息移到别处仍要有承担者。不能把同框、同字或缺少命令视作充分证明 |
| 5　编号和交付 | [捕获内分析](../../../computer_use_engine/interaction/read/accessibility/src/capture/analysis.rs)、[公开准备](../../../computer_use_engine/interaction/read/accessibility/src/compact.rs)、[按需构造](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms.rs)、[可见差分](../../../computer_use_engine/interaction/read/accessibility/src/render/visible_delta.rs) 连接 SDK、MCP 与历史 | 分开记录物化、渲染使用、MCP 已收块和历史仍保留的依赖。前一项不能证明后一项 |

这些阶段描述数据依赖。`Projection::compress` 里先记录原生边界，再对展示投影做局部调整。投影可提前确定有证据的语义归属。原始成员、位置、原始父链和关系仍可独立查询。预览可以提前申请别名，但别名只标识实际对象。宽度、字段转义和折行留在输出阶段。

### 从布局到正文的分界

1. `CompactRoot::prepare` 先获取或建立布局。此时只有轻量形态、源字段、动作证据、来源位置和语义投影。`LayoutShape` 不拥有格式化字段。正文复用本次捕获完成的布局。
2. `DisplayDemand` 收集行内来源、可恢复对象和集合字段。表格的真实行列跨度先按源坐标验证。披露、定位文字和等待字面量参与本次请求的取舍。
3. [字段选择](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms/demand.rs)按显示主体登记源 ID、父级、值需求和选择片段。`Show`、`Equivalent`、`Details`、`SelectionSummary`、`SharedStatus` 分别表达实际展示、等价、移到详情、选区摘要和共享状态。父标题与子标题等价、URL 归属和共享长标签也在此确认。`read_work(details=True)` 的 `demands` 在这一边界记录，尚未构造完整 Atom 或格式化槽。诊断关闭时无需建立追踪副本。
4. `selected_atoms` 消费刚才的决定。`instances` 记录实际构造，渲染逐项记录真实使用，公共前缀只在确实写出时记账。检查时按捕获、根、计划、主体、来源和槽名比较多重集，同时复核正文、详情和引用。[取消断点回归](../../../tests/regression/accessibility/test_display_selection.py)在选完字段、首个 Atom 之前中止，独立核对所选清单。具有恢复义务的请求单列 `recovery_atoms`，不能用常规请求的零值代替。

行内文字被折进父控件后，[受阻后台窗口的摘要](../../../computer_use_engine/interaction/read/accessibility/src/disclosure/groups/background.rs)有时需要一份完整的独立记录，供调用者从同次观察恢复。早先仅凭受阻就预先构造，导致三节点窗口重复工作。现在先检查窗口范围、阻塞证据与根的成员上界。根自身的来源不能计入子成员。上界小于已有的 12 项门槛时跳过这份备份。多根时上界可以多算，最终仍按确切子范围、原生窗口和收益决定能否摘要。这个条件仅决定展示备份，不影响读取、引用或操作资格。

[链接地址](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms/finalize/urls.rs)只有在作用域、上下文与展示标题相同的全部成员都具有完整、相同的地址时，才有资格移到详情。缺少 URL 的非链接也要参与同名比较。旧逻辑为每个组重复保存完整地址、标题和来源，实际核算仅需每次出现的原生证据。现直接借用标题分组，保留逐项身份、路径、范围、读取状态和地址。仅在追踪时保留同组的内部 ID，`presentation_evidence()` 的 `url_peers` 按该视图的公开引用输出，不再复制链接文本。正文及详情逻辑只依赖选择结果。带冲突、无追踪和换号对照见[选择回归](../../../tests/regression/accessibility/test_display_selection.py)。

### 完整与内部读取的字段独立性

[行格式化器](../../../computer_use_engine/interaction/read/accessibility/src/render/lines.rs)原本在输出最后一个辅助属性后，将该属性的显示文字用作控件当前值。这条沿用早期输出的规则会把滑块上限、最小步长、可见性或条目状态写进 `Value`，也会遮住后续值变化。现分别输出各字段。当前值只取该控件的真实值，满足条件时可以用对应的开关状态表达。未取得应有的值时保留缺失提示。修正同时作用于完整读取、内部紧凑读取和焦点提示。公开紧凑路径已独立决定字段，修正不改变它的结果。

[三端回归](../../../tests/regression/accessibility/test_display_selection.py)逐项检查当前值、范围、状态、可见变化与按引用细读。例子包含值 25、最大值 100 和最小步长 2 的同一滑块，明确要求 `Value: 25`，并要求改成 26 后可见。另一例为输入框只报告 `Item status: pending`，此时值仍然未知。源帧核对见[模式交叉检查](experiments.md)。

## 2　证据和规则迁移

### P1　原始报告

`SourceReport` 区分操作目录的可用性、命令和接收者、独立交互信号、定位属性和字段来源。重复但相反的状态记录冲突。`BoundsIndex` 记录正面积、零宽、零高、点、缺失、不完整、负尺寸、非有限、溢出，以及直接、可转换、未知或受限的空间。未知或不兼容的两份几何不能证明两对象相同。读取不会为补足这些证据额外探测提供方。

[报告回归](../../../tests/regression/accessibility/test_source_reports.py)与[几何回归](../../../tests/native/accessibility/geometry.rs)分别检查平台证据和空间。追踪时使用 `read_evidence` 查询，详情依据原始字段，已观察标记按内部编号直接查表。

小字符串保存在[有序值](../../../computer_use_engine/interaction/read/accessibility/src/value.rs)内部。至多 22 字节完整 UTF-8 可免单独堆分配，23 至 511 字节保持独占，至少 512 字节共享源缓冲。内联值私有、不可变，只接收完整 `&str`。短内容不能截断来满足容量。长内容比较尽量借用源范围。只有真正拼接出来的新文本需要重新分配。

### P2　判断增量

只有当父控件已具独立功能和名称，子项在确定的视觉单元内、完整被动、字段来源吻合且没有独立操作、选择、链接和额外状态时，才使用 UIA 的内部文字规则。单个私用区图形在此范围可省行。可读的短文字如 `DEG` 放在拥有它的按钮旁，保留来源。父名为空、子有动作或焦点、区域不符、字段冲突、目录不全时保留原入口。`Actions: AXShowMenu` 等有意义声明沿用可读写法。

装饰的原始变化仍在可见比较中登记，更新要能定位到承担者。图形本身可能是唯一变化信号，不能只比较上一帧和本帧打印出来的字符串。[正反例与撤回](../../../tests/regression/accessibility/test_control_display_text.py)覆盖此路径。

对于已有独立开关状态的控件，提供方没有另报值时不再添加 `Value: <unavailable>`。显式值证据、读取错误、状态冲突和未知状态仍有自己的表达，见[状态回归](../../../tests/regression/accessibility/test_toggle_reports.py)。不可用的动作目录不能写成已经确认的空目录。父级未读时也要保留子项独立报告。

### P3　逐项决定

| 规则族 | 处理方法和仍需保留的原因 |
|---|---|
| `share_empty_descriptions` | 按原始作用域收集有证明的空字段与适用成员。去掉与临时别名长度的耦合，实际声明在展示阶段结算 |
| `protect_spatial_regions` | 在标签改写前确认原生边界。只沿有证据的空包装识别真实分栏。公开紧凑模式移除投影后的相同扫描，其他视图保留独立行重排所需的位置处理 |
| `associate_labels` | 原生标签和反向边各建一次索引，记录冲突和几何关系。保留原位，跨平行分区不把标题转移成另一列唯一说明 |
| `compose_passive_text_lines`、`promote_description` | 仅改展示投影。保留原文范围、来源及原始说明。真实换行、单独的值和错误不能靠同字消去 |
| `merge_editors` | 仍要先确认复合控件的编辑接收者。焦点、选择和独立命令跟随真实成员 |
| `merge_control_labels`、`merge_region_labels`、`merge_repeated_text` | 记录被采用的源字段和原位，检查额外动作、独立内容与区域。禁止用派生字段重新证明重复 |
| `flatten_redundant_hierarchy`、`prune_layout`、`collapse_transparent_groups` | 透明包装可省行，位置及原始父链仍进入索引。对同框空组要求明确的被动证据，真实边界和操作控制保留 |
| `prune_empty_rows`、`reconstruct_outlines` | 继续读取原生行、层级与覆盖证据。可选空行、未展开、部分子项和不确定层级不等价于空容器 |
| 空间标签、空间行、区域、视觉链 | 使用局部候选索引和边界。几何不确定时只放宽对应局部的展示。预览沿用稳定顺序，不重复执行完整投影 |
| 行标题、派生容器标题、原生标题组成项去重 | 仍需确认来源关系、相同成员和完整性。原始文字位置由源索引提供，脱离已经渲染的字段槽 |
| `merge_owned_passive_content` | 保留控件内部被动内容和外置标签的区分。行内或省略由视觉单元中的信息需求决定 |
| `finalize_sources`、表格代表 | 前者结算投影的来源与去向，后者在布局后选择。表格展示依据实际声明、列、成员和例外复核 |

[来源回归](../../../tests/regression/accessibility/test_source_layout.py)覆盖省行后位置、单边关系、冲突、分离列、跨分区、换绑及撤回。旧样本的原始成员覆盖和省行去向见[对照数据](experiments.md)。完整性按源 ID 对账，省行次数下降本身不构成提升。

**分区消融。** 直接去掉第二次定位后，左侧滚动区外包一个全窗口空组时失去了左右提示。普通匿名左组还会在第一次分析后被拆散。现从分叉节点的各条分支出发，沿完整可见、无独立意义、已证实被动、与父同框或未报告矩形的单子组找到候选。仍需满足同作用域、原始分支、可比坐标、间隔和对齐约束。零宽、无效转换、独立菜单或竞争关系不能充当这类证据。每个单子包装至多在一个分叉点的探查中经过一次。原引用和父链不改写。[分区回归](../../../tests/regression/accessibility/test_layout_invariance.py)含普通组、滚动区、单侧 1 和 64 层、负屏坐标及信息缺失。若将来直接从原始成员构造视觉区域，须先证明移动标签和折叠包装后同样保住边界，才可撤掉前置保护。

**去向和长标题。** [展示归属](../../../computer_use_engine/interaction/read/accessibility/src/projection/editor.rs)按来源定位省行记录。迭代求最终承担者，压缩单一去向的路径，保留多目标顺序及原始边。一个原生静态标题完整且超过 160 个字符、在同一区域明确供多个控件继承时，可只展示一次文字并在双方列出关联。控件自有名称、短标题、部分读、局部视图、遮挡不一致、需要摘要或存在争议时保留局部信息。跨帧撤回和换号须分别核对。

## 3　布局、编号和输出

### P4　限制实际工作量

- [空间索引](../../../computer_use_engine/interaction/read/accessibility/src/geometry/neighbors.rs)按中位划分矩形包围盒。精确同框按相容对象分桶，保留平局和反向竞争。高密度检索有局部上限。超限放弃相关推断，保留可用信息。
- [唯一选择](../../../computer_use_engine/interaction/read/accessibility/src/geometric/decision.rs)仅在请求唯一不被支配者时使用两遍验证。需要完整前沿的调用保留原语义。[压力回归](../../../tests/regression/accessibility/test_spatial_work.py)同时检查比较量和结果。
- 预先索引父节点和成员位置，批量替换互不相交的视觉单元。区域连续区间使用前缀信息，重复记录复用父级资格，文档流缓存上下行结果。恢复成员使用前序区间和保护计数。浮点边界沿用原比较方向，避免把舍入误差变成新的重叠。
- [轻量输入](../../../computer_use_engine/interaction/read/accessibility/src/geometric/inputs.rs)取代 `AtomLayoutEvidence` 和旧槽镜像。控件与记录查询真实命令、状态、完整性和字段种类，模板和文本记录只取所需形态。最终共同前缀由实际角色、状态再确认，仅影响写法。

### P5　复用、详情和历史

[预览与换号](../../../tests/regression/accessibility/test_numbered_analysis.py)以同一次捕获为限。共享 `Analysis`，每根持有布局，正式编号通过[类型化改绑](../../../computer_use_engine/interaction/read/accessibility/src/semantic/bindings.rs)处理生成的引用与字段。用户原文、快捷键、列表序号和外观相似的数字不替换。并发持有旧视图时保留旧绑定，其他情况移动或按需复制受影响的记录。[详情索引](../../../computer_use_engine/interaction/read/accessibility/src/render/details.rs)首用才建立，后续定位请求的对象、边和问题。详情不接触设备。

完成视图只缓存最近一份完全相容的成功准备。别名、追踪、公开模式、窗口、恢复前缀、共享开关和等待字面量分别参与匹配。取消检查穿过布局和构造批次。失败不发布半成品，回调不在缓存锁内执行。旧引用不能因为新观察复用临时位置而改变含义。

小界面和命中缓存的请求可能从未达到一次批量检查。原生交付在进入时检查已传入的回调，[差分缓存](../../../computer_use_engine/interaction/read/delivery/diff/baseline.py)命中时也执行本次调用的检查。中断不得吞掉原异常，不得损坏上次完成的分析。无回调路径不创建定时器或新线程。

[长文本](../../../tests/regression/accessibility/test_read_text_work.py)在捕获内共享较大源值。按端点扫描 UTF-16 或字符位置，避免建立整篇的逐字符映射。摘要不能取代全文、细读和等待匹配。集合的行列范围和其他移交详情的字段只记录承担关系，[表格回归](../../../tests/regression/accessibility/test_collection_demand.py)检查跨行与例外。

逐格显示的完整矩形表中，每格已有验证过的行列号。若没有独立列、实际列名或表头，跳过重复的自动编号行和相应共享前缀计算。依赖位置的紧凑表、非连续列、跨格、部分表和带真实表头的表继续保留列说明。标题本身可按时，表头按钮独立可见。

[差分选择](../../../computer_use_engine/interaction/read/delivery/diff/pipeline.py)保留每棵树实际模式。[MCP 输出](../../../interface_adapter/mcp/output.py)在已确认交付的范围内记录前驱，[运行时](../../../interface_adapter/mcp/runtime.py)按真实块位置和摘要输出 `observationContext`。合并回复中未变的树继承自己的上一个有效来源。不同句柄的同名窗口不能借用基线。

[参考客户端](../../../computer_use_agent/history.py)校验摘要，优先保留最近一次观察及其前驱链，即使它后面还有动作回执。预算不足时按完整观察块裁剪。已丢失前驱的增量会明确提示使用相同范围的 `full=True` 补读。若连续收到同一前驱、同一摘要的未变化报告，保留一次必要的补读提示。独立变化、另一窗口的同文报告、动作回执、错误与停止语义分别保留。历史是客户端本地状态，MCP 不推断已经被外部客户端删除的内容。[历史回归](../../../tests/unit_tests/agent/test_tree_context.py)与[多帧实收](../../../tests/regression/accessibility/test_retained_delivery.py)分别覆盖 JSON 往返、外部逐出和表格例外。

## 4　仍需独立验证的范围

- 原始快照回放验证给定帧到 SDK、MCP 和参考客户端的结果。不能据此确认原生驱动采集完整性、后台无干扰或操作效果。需要在受控桌面执行读后操作和发布回退演练。
- 首选和累计代价需要相同题目、模型、上下文和标注。历史数字不移用到本轮，单个计算器的 token 改善也不能外推到整个 Windows 平台。
- 移动端只接入已授权的快照。真实设备握手、传输、重连、旋转期间的跨帧一致性与输入均需独立验收。

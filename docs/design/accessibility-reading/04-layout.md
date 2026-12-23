# P4　从完整证据构建视觉布局

[总览与进度](README.md) · 前置 [P3](03-relations.md) · 下一步 [P5](05-delivery.md)

**目标**是即使不同平台暴露的树深度、包装、坐标单位和枚举顺序不同，用户仍能读到相同的对象归属、主要状态、阅读顺序及操作入口。比较语义等价性，保持平台真实存在的差异。

以 [GeometricPlan::build](../../../computer_use_engine/interaction/read/accessibility/src/geometric.rs) 为唯一主布局入口。下面描述逻辑依赖。保留已有可验证的分区、局部组合与回退，不要求机械重排所有函数。

**运行位置为 Stage 3。** 以 Stage 1 的原位证据和 Stage 2 的关系为输入，输出视觉组织，交给 Stage 4 做信息取舍。本阶段可以确定某字段描述谁，不能依据准备省略哪些字段来决定谁是控件。

## 1　输入、输出和决策顺序

输入为当前根的语义森林、原始关系、可比较矩形及缺口、独立操作和字段证据、原生顺序、阅读方向、观察范围及预算。布局不可依赖动作是否写进正文、别名位数、当前 token 预算下是否截掉某行或最终措辞。

输出包括区域和单元、独立成员与布局专用成员、文字原位、角色及字段归属、阅读顺序、可选展示模板、冲突和局部回退记录。控件命令和实际矩形仍引用 P1 原始事实。

```text
对每个范围独立处理
  收集可靠的边界、成员、阅读约束与未测量对象
  缩小比较范围，构建局部空间索引
  用显式结构生成候选区域和复合单元
  在区域内推断行、列、留白、重复模式及标签关系
  检查候选之间的竞争、例外和覆盖
  生成布局成员和阅读顺序，按局部约束校验
  校验失败时恢复最小独立分支，并撤销依赖该决定的组合
  交给 Stage 4（P2）选择最简完整表达
```

先用直接证据生成初始候选，再让重复结构提供一次有界复核。后一步不能把自己推断的标签当成独立证据再给自己加分。保留原始支持集合，避免循环论证和无界迭代。

## 2　确定比较范围

### 2.1 可靠边界与候选边界

1. 按本次根、窗口、弹出表面、明确的菜单及模态范围分开。不同空间只有在存在可靠转换和共同语义范围时才比较。
2. 依据已确认的原生表格、列表、树、单元格、滚动视口、文档和有序容器形成局部范围。区域嵌套保留，避免以顶层大框吞掉所有子区。
3. 透明容器保留边界候选。若去掉它会使两组成员互相穿插、破坏列对齐、丢失标题、改变阅读顺序或跨越滚动区域，保留该分区。它仍可不占正文一行。
4. 用多行持续留白、重复边界、对齐起止位置和原生共同祖先辅助分区。某一行刚好有大空隙不足以判定分栏。宽标题、横跨列和单个大矩形单独处理。
5. 下拉菜单、输入法、工具提示和对话框可能覆盖底层对象。只有明确表面或层级证据才能解释覆盖。不得从二维相交推断谁收到点击，不能用其他应用遮挡排除后台内容。

复用 [区域](../../../computer_use_engine/interaction/read/accessibility/src/geometric/regions.rs)、[分区](../../../computer_use_engine/interaction/read/accessibility/src/geometric/partition.rs)、[范围](../../../computer_use_engine/interaction/read/accessibility/src/geometric/scopes.rs) 和 [原始关系](../../../computer_use_engine/interaction/read/accessibility/src/geometric/evidence.rs)。

### 2.2 空间特征

只对可比较且正面积的框计算下列值。使用同一区域的文字高度、中位控件高度、稳定间距作为局部尺度。可优先沿用已有 [alignment](../../../computer_use_engine/interaction/read/accessibility/src/geometric/alignment.rs) 的行兼容与锚点逻辑。

| 特征 | 算法 | 解读限制 |
|---|---|---|
| 包含度 | `area(A ∩ B) / area(较小者)` | 一个大面板也能包含全部控件，仍需所属关系 |
| 重合度 | `area(A ∩ B) / area(A ∪ B)` | 高重合支持同框候选，不能直接删除 |
| 同行程度 | `y 区间交长 / min(两高度)`、中心差、基线差 | 高容器和跨行文字不能把所有行串起来 |
| 列锚点 | 左、右、中心或按阅读方向定义的起止边 | 同一列允许右对齐数字和多行文字 |
| 相对间距 | 目标边距或中心差除以局部尺度 | 无尺度时保留未知，不能按 0 距离处理 |
| 竞争 | 其他近邻、遮挡关系、跨过的内容、同一锚点的冲突数 | 最近的对象可能在另一张卡片中 |

优先查完全相等的矩形桶，再查父子、重复行的对应位置和相邻区间。对近似比较使用可解释的局部误差。像素量化在比较副本上进行，原框不变。新增阈值先在开发集上做缩放、轻微偏移及边界两侧试验，再在未见样本验证。不能靠一个跨平台固定像素值解决所有场景。

## 3　处理单元和竞争关系

### 3.1 同框与包含

| 场景 | 组织方式 | 保护项 |
|---|---|---|
| 无名包装与单个按钮同框 | 一个视觉单元，按钮为主要目标 | 包装的空间或作用域仍可查 |
| 工具栏有菜单，子按钮有独立按压 | 一个单元内保留相应接收者 | `AXShowMenu` 不得移给错误对象，`AXPress` 仍绑定按钮 |
| 父子都能执行同名动作 | 保留独立入口，除非有原生等价接收者证据 | 同名命令不证明结果相同 |
| 单个控件内含字形、标题、单位 | 保留多个原始位置，交给 P2 决定行内内容 | 状态、单位、快捷键和链接 |
| 兄弟完全重叠且无可信层级 | 分别保留，必要时标明所属区域 | 不猜唯一可点击者 |
| 超大画布与多层虚拟控件 | 以已报告虚拟对象和其作用域组织 | 不能用画布框替代每个子元素位置 |

检查 [compound](../../../computer_use_engine/interaction/read/accessibility/src/geometric/compound.rs) 和 [units](../../../computer_use_engine/interaction/read/accessibility/src/geometric/units.rs)。复合单元同时持有标题框、状态框和操作框。外接框跨越的空白区域不能用来吸收其他文字。

### 3.2 标签和控件配对

对每个区域构建局部候选。先保留所有可信原生边，再为未解析的项生成同记录、同行、上下邻近、同列和重复位置候选。避免整个窗口全连接。

- 有明确的原生关联且无矛盾时，语义所属优先。标签在开关左侧相隔很远仍可配对。
- 对一标多控、一控多说明及组标题使用多目标关系。默认一对一仅用于已有该语义依据的局部匹配。
- 只在同一待解决问题内比较证据。沿用 [decision](../../../computer_use_engine/interaction/read/accessibility/src/geometric/decision.rs) 的支持、违反、缺失和归一化残差四维比较。支持不少、其余三项不高且至少一项更优才支配另一个候选。
- 候选都缺少独立正证据时，即使只剩一个也可以未决。有两个互不支配的归属时，保持各自引用和文字，允许在同一记录中并列。稳定排序只能让输出可重复，不能替模型裁决归属。
- 处理多个标签争抢一个控件时比较整个局部分配。可靠的单调列可按行顺序用允许跳过空项的有界匹配。禁止按遍历先到先得，禁止把真实空行向下错配。候选过多时保留原结构。

**双列示例**　第一行左边“终端”、第二行左边“浏览器”，两个开关都靠右。若一行新增一段两行的说明，行高改变。先按已确认行边界和两列锚点分配，说明仍随第一行，第二行不能被长说明挤到错误开关。若只有一个无边界的标题处在两个开关的正中间，又无标签边，则三个对象保持可区分。

## 4　组织记录、表格与阅读顺序

### 4.1 建行与重复模式

1. 从已确认行或短文本、控件等稳定元素建种子。按共同 y 带和局部尺度分配。每加入一项重新检查整行一致性，避免 A 接近 B、B 接近 C 即把三行合并。
2. 从多行收集重复锚点，检查列顺序、缺项、空间间隔和竞争。大图片、跨行单元格、多行说明挂到对应记录，再验证没有串列。特殊首行和例外不强套模板。
3. 先使用明确的表格索引、标题关联、跨度、排序命令和层级。只在缺失部分使用视觉对应。没有证据时将视觉列当作显示组织，不宣称原生表格行号、总数或排序方向。
4. 重复单元按角色、内容类型、主操作和相对位置组织。忽略透明包装的深度差异，允许可选字段。模板必须同时说明每一列归谁、空单元格在哪里、哪些行例外。
5. 标题属于哪一列就贴近哪一列。行代表不能替代其中独立的按钮、复选框、链接和编辑器。对只读部分列、粘性标题、跨页或动态加载保留范围和继续入口。

示意输出，引用来自底层对象，表头可操作时额外保留表头本身的编号和真实命令。

```text
名称                       大小      操作
21 报表.pdf                2 MB      23 按钮 删除
31 报表.pdf                5 MB      33 按钮 删除
41 说明.txt                          43 按钮 删除 (disabled)
```

空单元格不能使后续列左移。无法可靠排齐或模型对齐困难时，用逐行明确字段名表达。窄屏上按“标题、说明、状态、该行操作”组织，不依赖固定宽字体。对 [rows](../../../computer_use_engine/interaction/read/accessibility/src/geometric/rows.rs)、[columns](../../../computer_use_engine/interaction/read/accessibility/src/geometric/columns.rs)、[patterns](../../../computer_use_engine/interaction/read/accessibility/src/geometric/patterns.rs)、[records](../../../computer_use_engine/interaction/read/accessibility/src/geometric/structure/records.rs) 分别建立反例。

### 4.2 阅读顺序

- 先遵守已确认的内容流、菜单、树和列表顺序，保留文档内嵌链接及文本范围。视觉左右关系不能把整个多列文档排成逐行穿插。
- 先排区域，再排记录，最后排记录内成员。行内方向从明确语言、原生方向和局部文本证据取得。RTL 记录内不反转数字、快捷键或原始字符串。混排或竖排证据不足时使用可靠源顺序。
- 为有约束的顺序生成有向边，使用 [稳定顺序和环处理](../../../computer_use_engine/interaction/read/accessibility/src/geometric/order.rs)。区分原生顺序与空间推断边。发生冲突时先撤回相应推断。仍有环时仅该连通分量恢复源顺序。
- 未测量对象保留在可信语义父级和已知相邻项附近，不能全部丢到文末。重排带有焦点、选区或目标入口的内容时核对前后上下文。

## 5　成本与回退

按区域排序、扫描行带、矩形哈希和已有明确边建立索引。设 n 为源元素数，e 为真实关系目标边数，k 为局部候选实例数。常态目标为 `O(n log n + e + k)` 时间和 `O(n + e + k)` 空间，前提是候选产生和检查均有界。另计索引访问、实际比较 q、候选成员遍历和局部匹配工作。k 很小也可能隐藏大量扫描。见[工程效率实施指南第 3 节](efficiency.md)的逐类实现和反例。

当前 `frontier` 在[列锚点](../../../computer_use_engine/interaction/read/accessibility/src/geometric/columns.rs)和[视觉记录](../../../computer_use_engine/interaction/read/accessibility/src/geometric/structure/records/visual.rs)中仅用于判定是否有唯一未被支配项。对现有四维支配关系，可先求每一维的最优值，再检查是否恰有一个候选同时达到这些值。平局和无解仍未决。先运行指南的等价性实验，再对实际分组测量。不把这个替换用于要求完整前沿的调用。

- 同一矩形桶有大量成员时按真实父级、角色、关系和能力分组检查，避免每个对象两两比较。保留每个独立目标。
- 单行大量不确定候选、深树、全屏重叠、含环关系和异常跨度分别设工作量统计。在已有预算检查点限制推断工作量。触及上限只省去昂贵推断，继续输出可验证的源结构。
- 对产物运行 [validation](../../../computer_use_engine/interaction/read/accessibility/src/geometric/validation.rs)。发现串区、重复主引用、无主来源、跨列错误、断环或悬空成员，撤销最小依赖子树，恢复原生层次及动作，再重新核对 P2 覆盖。避免失败后再次完整规划。
- 追踪输出区域规模、比较对数、支配或未决原因、回退范围及耗时。另列总候选数与实际参与比较数，防止截断掩盖算法退化。

## 6　完成条件

- [x] P4.1 对同一语义生成深包装、扁平、缺框三版，目标和状态相同，布局差异可以解释。[树形对照](../../../tests/regression/accessibility/test_layout_invariance.py)
- [x] P4.2 表单、列表、卡片、表格、工具栏、文档、弹层、移动窄屏八类通过正反例。[场景回归索引](validation.md)与[移动端正反例](../../../tests/regression/accessibility/test_mobile_layout.py)
- [x] P4.3 覆盖缩放、负屏坐标、RTL、混排、长标题、空列、跨行、重排、竞争和无解。[布局原生回归](../../../computer_use_engine/interaction/read/accessibility/src/geometric/tests.rs)、[空间竞争](../../../tests/regression/accessibility/test_spatial_work.py)、[表格例外](../../../tests/regression/accessibility/test_collection_demand.py)
- [x] P4.4 仅破坏一个区域时相邻分区与目标不变，未发生额外平台读取。[损坏单区](../../../tests/regression/accessibility/test_layout_invariance.py)、[局部恢复](../../../computer_use_engine/interaction/read/accessibility/src/geometric/tests.rs)
- [x] P4.5 压测深链、宽表和同框密集输入，记录比较量、峰值内存、p95、p99、回退与取消。[压力结果](experiments.md)与[中断复现](../../../tests/manual/observation_work.py)
- [ ] P4.6 Finder 同名表内外目标、Linux 文件列表、Windows 多按钮控件和未见应用的配对首选均完成复核。______
- [x] P4.7 E4、E5 逐档报告索引访问量、k、q、最大分组和恢复范围。唯一最优者位于末尾、并列、交叉和无解时结果与参考算法一致。[回归](../../../tests/regression/accessibility/test_spatial_work.py)、[实验记录](experiments.md)

优先运行 [网格对齐](../../../tests/regression/accessibility/test_grid_alignment.py)、[表格可见行](../../../tests/regression/accessibility/test_table_visible_rows.py)、[跨列轮廓](../../../tests/regression/accessibility/test_outline_spanning_rows.py)、[视觉记录](../../../tests/regression/accessibility/test_visual_record_delivery.py) 和 [重复工具栏](../../../tests/regression/accessibility/test_repeated_toolbar_controls.py)。

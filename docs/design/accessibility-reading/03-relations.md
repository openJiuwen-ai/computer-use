# P3　建立明确关系，推迟结构合并

[总览与进度](README.md) · 前置 [P1](01-evidence.md)、[P2](02-information.md) · 下一步 [P4](04-layout.md)

**目标**是在几何分析之前保留每个有用的文本位置、容器边界、交互对象和不完整性。能确认的语义关联及时提供给下游。独立展示与字段去重等决定在布局后统一完成。

**运行位置为 Stage 2。** 本阶段输出有来源的关系及候选，交给 Stage 3。Stage 4 才决定是否占用独立展示位置。进度表中先完成 P2 只表示可以先验证信息取舍规则。

## 1　当前风险和切入点

[Projection::compress](../../../computer_use_engine/interaction/read/accessibility/src/projection.rs) 的局部遍历会改写字段、提升子节点、移除中间节点并记录来源。[GeometricPlan::seed](../../../computer_use_engine/interaction/read/accessibility/src/geometric.rs) 以 `projection.visible_order()` 建立主布局块。部分已折叠证据可在[区域恢复](../../../computer_use_engine/interaction/read/accessibility/src/geometric/regions.rs)和[视觉记录](../../../computer_use_engine/interaction/read/accessibility/src/geometric/structure/records/visual.rs)中找回。原始事实通常仍在，通用算法却需要逐个猜哪些来源应恢复。

先查看 [Projection 编辑](../../../computer_use_engine/interaction/read/accessibility/src/projection/editor.rs) 内的 `adopt`、`suppress`、`elide`、`fold` 和 [校验](../../../computer_use_engine/interaction/read/accessibility/src/projection/whole.rs)。已有 `native_fields`、`native_children`、`text_sources`、`source_refs` 和 `elisions` 能连接原始与展示来源。`native_children` 是投影保留的原始子边视图，涉及多父、非树边、不完整性还要核对 `FactSnapshot`。

**最小切入点**是在第一次改写前由源节点记录布局输入成员，在原有规则识别关系时登记来源及归属。P4 的几何分析读取这些证据。避免用一份提前改写的字段既证明归属又证明被合并对象确实重复。

## 2　分批迁移表

表格按规则族组织。每批分别验证新旧可观察差异，再删除对应的前置最终决定。没有测到样本的分支也要有最小测试。

| 规则 | 前置仍要做 | 交给布局或最终展示 | 核心反例 |
|---|---|---|---|
| `share_empty_descriptions` | 标记同范围、完整的共享候选 | 确认实际成员和例外 | 空描述变有值，页面只剩部分成员 |
| `associate_labels` | 读原生标签边、方向、明确目标、主副标题 | 保留文字原位，决定是否行内及是否需要独立引用 | 分离的左右列、标签还有链接、一标多控 |
| `protect_spatial_regions` | 记录既有区域边界和证据 | P4 统一解释边界，验证后移除重复保护 | 透明组与真实分区同框 |
| `compose_passive_text_lines` | 记录文本来源、顺序、语言、范围及断行证据 | 决定连续文本、换行和引用 | 两行相同数字、跨栏文本、链接 |
| `promote_description` | 标识无名称时可作说明的字段 | 决定标题样式，保留描述来源 | 同时存在值、placeholder 或错误 |
| `merge_editors` | 复合控件及编辑成员的真实接收者 | 编辑入口、选区、焦点和标签是否共行 | 父支持选择，子可编辑，两者焦点不同 |
| `merge_control_labels`、`merge_region_labels` | 确认候选所属控件或区域 | 对照兄弟、空间及独立能力再决定 | 标题自身有动作或属于两个组 |
| `merge_repeated_text` | 标记同源或文字相等，保留出现次数 | 根据字段语义及上下文去重 | 输入值与名字相同、两条相同交易 |
| `flatten_redundant_hierarchy`、`prune_layout`、`collapse_transparent_groups` | 标记透明度、结构边界和可能省行的容器 | 保留边界参加 P4，最后再提升显示成员 | 两张卡片、分隔区域、滚动容器 |
| `prune_empty_rows` | 保留行号、占位、成员及覆盖证据 | 判断真空行和是否要保持列对齐 | 空白可选行、虚拟化未展开行 |
| `reconstruct_outlines` | 记录原生层级和可验证的父子边 | 构造展示层次，保留折叠和缺行 | 不完整深度、重复标题 |
| `associate_spatial_labels`、`group_spatial_rows`、`describe_spatial_regions`、`mark_visual_chains` | 提供局部候选和现有边界 | P4 统一比较并决定视觉单元、行和区域 | 窄屏折行、跨边界同一高度、已有有序列表 |
| `deduplicate_row_captions`、`deduplicate_derived_container_captions`、`fold_native_caption_components` | 记录源字段、完整性和派生路径 | 首选已验证归属，控制重复标题出现位置 | 名称从行转到单元格、只读一列 |
| `merge_owned_passive_content` | 保留既有内部标题判断与空间保护 | 在 P2 处理行内或省略 | 移出控件的 WPF 标签、新增焦点 |
| `finalize_sources` | 校验候选来源，保留未决关系 | 展示确定后统一结算来源和去向 | 连续折叠、多目标、来源环 |

源码入口包括 [局部遍历](../../../computer_use_engine/interaction/read/accessibility/src/projection/rules.rs)、[原生标签](../../../computer_use_engine/interaction/read/accessibility/src/projection/rules/labels.rs)、[控件成员](../../../computer_use_engine/interaction/read/accessibility/src/projection/rules/members.rs)、[空间关系](../../../computer_use_engine/interaction/read/accessibility/src/projection/spatial.rs)、[内部被动内容](../../../computer_use_engine/interaction/read/accessibility/src/projection/owned_content.rs)。`select_row_representatives` 在布局之后，继续由集合处理，防止提前选择代表。

## 3　实现次序

### 3.1 建立可独立查询的来源和关系

沿用当前根的稠密索引。每个来源保留原生父级、成员、顺序和范围。关系记录使用真实对象 ID，记录正反向证据、报告完整性、是否来自候选、是否可跨当前观察范围解释。只在需要反查时建立反向索引。

给每个对象区分四种贡献，可同时成立。

| 贡献 | 例子 | 布局后的可能结果 |
|---|---|---|
| 空间边界 | 无名卡片容器 | 只产生一个分区 |
| 文字位置 | 设置项的左侧标题 | 文字并入开关，原位置仍参与列判断 |
| 交互入口 | 嵌入按钮、链接、编辑对象 | 独立引用，允许贴在同一行 |
| 内容及覆盖 | 空格、分页、列标题、错误提示 | 正文、共享、细读或缺口 |

先只记录，验证候选集合完整且输出不变。然后在单一规则族上让几何分析实际读取来源。原字段由同一位置持有，候选仅引用。避免同时生成两份完整树或用不同的可见编号连接两次计算。

按[工程效率实施指南](efficiency.md)先建真实边索引。对重复标题先按来源路径、出现次数和片段范围识别同源，再按局部范围、字段语义、长度和摘要缩小文本比较集合。精确复核原文、完整性和所有者，哈希命中不能直接省略。深树缓存已解析的区域和父链信息，防止每个叶子反复爬到窗口根。预览不得另建一份等价的全量候选图。

### 3.2 先迁移原生标签

```text
按原生范围收集所有标签边，包括一对多和多对一
对每个标签 L
  保留所有原生目标、声明方向和完整性
  标记 L 的独立内容、子链接、动作、位置及与控件的共同区域
  若目标唯一、关系明确，建立标题候选，暂不移动 L
  若有多目标，保留共享标题或组标题，不能任选第一个目标
  若来源冲突，保留各原生声明，空间只能帮助排列
布局确认后
  按 P2 输出标题或关系，结算字段来源和展示所有权
```

原生标题关系可以提高语义可信度。若目标已有不同名称，保留可区分的额外说明，避免把原名称覆盖掉。明确原生关系与不同列或不同视口发生冲突时，记录为冲突并让双方仍可识别。空间推断不能改绑原生对象。

**系统设置最小实验**

| 步骤 | 唯一变化 | 必须观察到的结果 |
|---|---|---|
| 原始 | 标签 L 在 `(356,806,58,24)`，开关 C 在 `(762,812,36,16)` | 布局能同时查询两框、原始父级和标签边，正文指向 C |
| 位置 | 把 L 移到 y=846，下一行旁 | 空间证据改变。允许最终文字不变，不能只凭靠近改绑 |
| 语义 | 调整 L 的明确目标，保持文字和矩形 | 旧归属撤回，新归属可识别，差分不能报无变化 |
| 能力 | 给 L 增加链接或操作 | 保留 L 的独立入口，C 的值和命令不变 |
| 缺口 | 去掉双向边，保留行容器 | 优先同一行及重复结构。仍有竞争时分别展示 |

### 3.3 再迁移透明组、文字和复合编辑

- 从最容易损失边界的展开规则开始。在卡片、表格、滚动区域和菜单下验证原边界可查，显示可以更扁平。
- 同源文字合并用来源路径、原范围和完整性核对。两个来源不同但文字相同的情况交 P2 结合归属判断。部分片段不能抵消完整正文。
- 编辑器把标签、文本呈现者、输入接收者和选区拥有者分开。相同矩形只支持同一视觉单元假设。保留用户能用的真实编辑入口，不能把动作复制给容器。
- 迁移局部空间规则时复查 `defer_visual_composition` 的两条分支。公开紧凑路径不重复建行或分区，其他模式维持其详细程度及原始绑定。

### 3.4 处理现有结构校验

`GeometricPlan` 当前要求主块和引用有明确关系。布局专用成员可以通过单元的来源列表、辅助位置和区域边界暴露，无须为它们强造正文引用。需要独立处理的来源进入布局主块。分别校验以下集合。

1. 所有观察来源都参与相关计算或有明确不参与理由。
2. 每个布局成员有确定的所属区域。多目标关系可多处引用，不能多次声明自己是同一正文主体。
3. 需要独立展示的目标恰好有一个主位置，允许其他位置按引用说明。源顺序仍可恢复。
4. 折叠和展开记录保留最终去向，也能在追踪中还原中间转移。已有字段若只保存最后一次折叠，补充诊断事件，不能反推完整历史。

若新布局失败，恢复受影响子树，撤销依赖该子树的合并、共享和行代表。优先沿用 [局部校验与恢复](../../../computer_use_engine/interaction/read/accessibility/src/geometric/validation.rs)。原生查询错误、超时和取消按原合同传播。杜绝通过放宽校验把来源缺失当作正常布局。

## 4　退出条件

- [x] P3.1 对迁移表每行记录继续前置、延迟、删除或仅兼容模式保留的决定及原因。[实现记录](implementation.md)
- [x] P3.2 系统设置、Finder、活动监视器标签可按原位置参与布局，单独移动时追踪可见。[回归](../../../tests/regression/accessibility/test_source_layout.py)、[实验记录](experiments.md)
- [x] P3.3 LocalSend 型大容器、WPF 内外标签、复合编辑、多目标标题正反例通过。[容器](../../../tests/regression/accessibility/test_layout_invariance.py)、[复合标题](../../../tests/regression/accessibility/test_compound_caption_delivery.py)、[编辑](../../../tests/regression/accessibility/test_editor_value_sharing.py)、[多目标](../../../tests/regression/accessibility/test_source_layout.py)
- [x] P3.4 旧样本中 402 项去向逐项可解释，或以独立新样本列出覆盖差额。不得用前置退出数量归零代替效果。[实验记录](experiments.md)
- [x] P3.5 详情、局部读取、焦点、分页、命令、原始引用及相邻区域不受损。[实现记录](implementation.md)
- [x] P3.6 已替换的容器恢复、重复合并和保护逻辑经消融验证后撤除。仍有真实依赖者列明原因与退出条件。仍有提前保护原生分区的需求，迁移决定和退出条件见[实现记录](implementation.md)。 公开紧凑路径的分区消融已完成，见[实验记录](experiments.md)。
- [x] P3.7 按 E1、E3、E6 核对增加包装、重复长标题、预览换号时的边访问和源文字复制量。每个兼容根只建立一次完整关系，所有新增来源可追溯。[长标题回归](../../../tests/regression/accessibility/test_read_text_work.py)、[来源统计](experiments.md)

优先覆盖 [目标保留](../../../tests/regression/accessibility/test_read_target_preservation.py)、[原生包装文字](../../../tests/regression/accessibility/test_native_text_wrappers.py)、[独立标题](../../../tests/regression/accessibility/test_independent_item_caption.py)、[保留分组上下文](../../../tests/regression/accessibility/test_retained_group_context.py) 和 [标题归属](../../../tests/regression/accessibility/test_column_header_ownership.py)。

# P2　按上下文判断信息增量，先改善最终展示

[总览与进度](README.md) · 前置 [P1](01-evidence.md) · 下一步 [P3](03-relations.md)

**目标**是在当前布局已经识别归属的场景中，让模型少读包装和重复描述，同时不丢内容、目标、状态、动作及探查入口。首批只改确认归属的局部单元。P3、P4 扩展版图后复用同一套判据。

**运行位置为 Stage 4，严格位于完整布局之后、完整 Atom 构造之前。** 输入是 Stage 1 的原始事实、Stage 2 的关系、Stage 3 的单元和本次可用上下文。输出是[轻量展示计划](contracts.md)，让 Stage 5 能按主体和字段直接生成结果。

## 1　怎样判断一项信息是否冗余

设 `C` 是当前读者能够依赖的上下文，含窗口、区域、记录、已显示成员、实际可见共享声明和仍有效的已交付历史。`x` 是一个字段、标签、容器或命令说明。可以问七个问题。

| 去掉 x 后 | 有变化时的处理 |
|---|---|
| 能否区分同名或相邻目标 | 保留所在分区、列、行标题、所属对象或独立引用 |
| 能否理解实际值、单位、选区、方向与错误 | 保留值、单位、状态和适用范围 |
| 能否知道下一步可对谁做什么 | 保留可执行入口、非默认命令及接收者 |
| 是否失去独立内容、阅读顺序或关系 | 保留文字、链接、层次或归属 |
| 是否会把缺失、未知、禁用、空值当成同一回事 | 保留确定性和必要报告 |
| 是否失去后续细读、翻页、局部等待所需的地址 | 保留原入口和必要来源 |
| 下次仅改变 x 或其归属，用户是否需要知道 | 保留差分依赖，必要时保留正文声明 |

如果 x 提供必要信息，但独立整行没有增加含义，则将必要部分并入明确的所属单元。若多个成员共享同一事实且集合明确，可以只声明一次。只有增量为空且无重要歧义时才能直接省略。

**上下文必须真实可用。** 父标题只在另一个窗口、已被截掉的段落、上一份未交付基线、只能手动查询的详情里出现，都不足以证明当前上下文完整。正文中的同一字符串可能属于另一个人、文件、列或字段。

## 2　算法与集成位置

**迁移期。** 在 [CompactRoot::prepare](../../../computer_use_engine/interaction/read/accessibility/src/compact.rs) 获得现有 `GeometricPlan` 后，先利用[字段归属](../../../computer_use_engine/interaction/read/accessibility/src/content.rs)、[记录](../../../computer_use_engine/interaction/read/accessibility/src/content/record.rs)和[共享](../../../computer_use_engine/interaction/read/accessibility/src/sharing.rs)已有入口验证判据。旧布局仍需 Atom 时，明确登记其额外构造成本。新规则直接使用原始事实和来源，禁止继续添加对成品文本的依赖。

**最终路径。** Stage 4 在创建任何完整 Atom 前列出要交付的主体、字段及其依赖。`policy` 中决定信息去向的部分在此完成，决定如何写出文字的部分交给 Stage 5。[原子字段最终化](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms/finalize.rs)只消费已定计划。P5 迁移完成后删除旧的全量构造依赖。

1. **列出候选。** 只处理同一明确单元内已有归属证据的来源。记录原始 owner、接收者、字段语义、原文及范围、完整性、操作、角色和焦点。标注可拆除部分，例如包装行、重复名称、属性标签、空描述。
2. **先锁定必须表达的事实。** 独立动作、同名消歧、当前值、显式受限状态、输入焦点、错误、链接、分页和必需定位信息优先。可在同一行表达多个独立引用。
3. **按证据选表达方式。** 依次考虑独立、行内、同源合并、共享、按需细读、纯装饰省略。文字等价仅限证据允许的字段和范围。不要仅靠子串、模糊匹配或相同标题判断覆盖。
4. **检查覆盖。** 对每项被折叠事实记录可见承担者或装饰理由。若 A 依赖 B，B 又依赖 C，最终必须能追到仍存在的 C。循环、失效、范围不符或不确定时恢复相应原项。不能把两个重复项同时删掉。
5. **收敛到一个展示计划。** 字段、组、表格、行代表、共享和详情从同一份归属读取。只在多个表达同样可靠时优先选短且易读的版本。渲染器负责格式与转义，不扫描完成的字符串再删行。
6. **声明交付依赖。** 在计划中列出共享标题、成员、例外、引用和提示的依赖。Stage 5 根据实际裁剪或差分检查这些依赖，失效时局部补回，无法恢复则明确缺口。不得把本轮省去的内容登记为成功送达。

实现时用按来源和承担者建立的索引维护依赖计数。反事实问题用于制定规则和离线测试，生产时不为每个字段重渲染整份观察。

### 一个可验证的计划样例

假定下面四项都在同一计算器内。用 A–D 表示源 ID，尚未分配新公开编号。以下仅示意与按钮和内部文字有关的选择。

| 源 | Stage 3 的结论 | Stage 4 的字段去向 | Stage 5 的完整 Atom 需求 |
|---|---|---|---|
| A 加号按钮 | 独立操作对象 | 保留按钮名称、状态和必要动作 | A |
| B 私用区字形 | 位于 A 内，且有充分装饰证据 | 省略字形，保留原因及来源 | 无 |
| C 度数切换按钮 | 独立操作对象 | 保留 C 的名称、状态和必要动作 | C |
| D 表示 `DEG` 的被动文本 | 位于 C 内，无独立动作 | C 的行内内容引用 D 的原文片段，登记 D 改变会影响 C | 无需单建 D |

这四个源只需要 A、C 两个完整渲染对象。原始绑定不变。若 D 新增可操作链接，则重新判定其增量，保留 D 的独立引用及命令。若 C 的说明仍由 D 提供，可继续复用源片段。这里的数量只对应这个样例，不能推广成压缩比例。

## 3　第一组实现　控件内标签

### 3.1 确认归属

首批选择有明确原生父子或标签关系、没有竞争所有者、位于同一区域的被动文字或图像。对空间推断要求有可比较位置及可信的包含、对齐或一致的重复结构。原生双向标签可以与目标分离。几何冲突需要保留来源供 P3、P4 处理。

逐项排查独立交互、焦点、选择、可编辑、链接、额外状态、独立子内容、关系页、声明不完整、其他控件引用、差异来源和明确的操作路径。命中一项时只放弃受影响的省略。仍可把安全字段自然合并。两个 UIA 标志为假、单个子节点、静态文字角色、相同坐标均不足以单独证明装饰性。

### 3.2 决策表

| 输入 | 必要证据 | 交付示意 |
|---|---|---|
| 已命名“加”按钮，内含 U+E948 | 字形只服务该按钮，父名完整，子无新增能力、状态或内容，另有装饰佐证 | `95 按钮 加` |
| 未命名按钮只有图标 | 意义未确定 | 保留按钮引用、可得描述和图标来源，不猜功能 |
| “对数”下有 `log` | 屏幕字样能帮助匹配，只有一个所属按钮 | `69 按钮 对数 (log)` |
| “度数切换”下有 `DEG` | 文字能区分当前显示 | `21 按钮 度数切换 (DEG)`。变为 `RAD` 时必须交付 |
| “七”下有 `7` | 字形与用户所见匹配 | `116 按钮 七 (7)` |
| 同名 WPF 复选框和内部文字 | 完整同义标题，核对是否影响原生名称查找 | 复选框、勾选状态、特殊命令保留。有重名或借用关系时保留消歧信息 |
| “保存”旁有“保存”链接 | 独立链接目标 | 两个引用分别可见，角色明确 |
| 输入框名为“姓名”，值也为“姓名” | 名称、当前值、占位符可分别变化 | 明确区分字段，不能只剩一份无标签文字 |

### 3.3 如何认定图标或空白可省

同时满足明确归属、无独立交互、无新增内容、无未决异常和装饰佐证，才允许压掉独立图标行。装饰佐证可来自提供者明确报告、重复同构控件中的固定被动字形位置、同源的可理解名称与图标描述。私用区码点本身只是候选线索。

- 如果字形是唯一的勾选、告警、排序、展开方向或可辨认状态，保留。不能凭码位猜含义。
- 一个文字节点内部含零宽连接符、方向控制、组合符、emoji 或正文字间分隔时保留原文。仅对独立的纯占位候选检查几何、原文范围、编辑焦点及动作。
- 不能一概删除含 `AXShowMenu` 的零宽节点。确认各成员的命令、参数、接收者、来源和范围后，才能共享表达。尚不清楚菜单归属时保留原入口。
- 纯字形变化有可能首次暴露状态。即使上一帧判定装饰，来源变化也必须重新判断。缺少状态等价证据时，下一帧展示该差异并绑定原对象。

### 3.4 同名提示是否真的冗余

**名称查找结果属于上下文。** [已有回归](../../../tests/regression/accessibility/test_independent_item_caption.py)覆盖了一个容易误判的例子。一个按钮和内部被动标签都报告 `Save`。即使屏幕只画一份文字，按名称查找仍然可能命中两个对象。只把标题放在标签上时，查找还可能只命中标签。用户如果依据正文写 `app.element("Save")`，结果会随原生名称来源改变。

| 按钮原生名称 | 标签原生名称 | 当前 AX 夹具按名查找 | 正文应保留的区别 |
|---|---|---|---|
| Save | Save | `ambiguous_target` | 原生重名与可直接使用的按钮编号 |
| Save | 空 | 命中按钮 | 可按按钮名称或编号定位 |
| 空 | Save | 命中标签 | 说明标题来自标签，保留真实按钮编号 |

因此 `same name on label 2` 或 `caption from label 2.Name` 可能有实际增量。只有证明查找语义、身份及撤回仍能正确表达，才允许将同等信息写得更自然。不能仅为节省文字把原生查找从多匹配改为只命中当前展示代表。现有名称查找的歧义也不能阻止模型直接使用已知编号。

在仓库根目录按 P0 的 Python 环境运行下段。测试用的 `document` 按源顺序编号以隔离结构变化。正式交付另用 P0 主路径。第一段跨三个提供者依次构造动作目录完整为空、有独立命令、目录未知的内部标签。第二段只改变标题来源，核对查找和差分。

```python
import sys
sys.path.insert(0, "tests")
from computer_use.interaction.read.accessibility._native import require_read_engine
from regression.accessibility.test_independent_item_caption import ax_caption, item, native_save_target
from regression.accessibility.test_read_target_preservation import delta, document

engine = require_read_engine()
for platform in ("macos", "windows", "linux"):
    views = [
        document(engine, item(platform, "Save", label=True, commands=flag))
        for flag in (False, True, None)
    ]
    passive, active, unknown = views
    assert all(v[0].refs == passive[0].refs for v in views)
    assert passive[0].refs["2"] == "target"
    command = {"macos": "AXPress", "windows": "Invoke.Invoke", "linux": "click"}[platform]
    commands = active[0].capture.node_view("target", ["actions"])["actions"]
    assert any(action["key"] == command for action in commands)
    assert "2" in active[1].parts[0].prepared.refs and "2" in unknown[1].parts[0].prepared.refs
    assert command in active[1].text and active[1].text != passive[1].text
    assert unknown[1].text != passive[1].text
    assert delta(active, active) == "Tree: unchanged"
    assert delta(passive, active) != "Tree: unchanged"
    assert delta(active, passive) != "Tree: unchanged"
    print(platform, *(view[1].text for view in views), sep="\n")

both = ax_caption(engine, "Save", "Save")
owner = ax_caption(engine, "Save", "")
borrowed = ax_caption(engine, "", "Save")
assert native_save_target(both[0]) == ("failed", "ambiguous_target")
assert native_save_target(owner[0]) == ("matched", "owner")
assert native_save_target(borrowed[0]) == ("matched", "target")
for previous, current in ((both, owner), (owner, borrowed), (borrowed, both)):
    assert delta(previous, current) != "Tree: unchanged"
```

检查三个平台的独立命令实际属于 `target`，不能只看正文中出现过同名命令。合成样例用于快速定位。正式回归还需将操作归属与正文位置、实际发出的更新、原命令目录逐一对应。

## 4　第二组实现　节点内字段和节点间共享

**有意义的描述照常展示。** 沿用现有 `Actions: AXShowMenu`、`Shortcut:`、`Value:` 等样式。新增表达首先验证模型是否能正确读懂，避免新增符号表、缩写说明或把隐含规则交给模型解码。

| 常见冗余 | 允许处理 | 必保留的例外 |
|---|---|---|
| 角色被通用名与本地化名重复描述 | 含义一致时选择一个易读名称 | 本地化名称携带子角色、单位、用途 |
| Name 与 Value 完全相同 | 被动、同源、完整且无独立状态时合成一份内容 | 输入、范围、选区、状态、可变内容 |
| 大量空说明 | 已确认完整且没有识别价值时省略或共享 | 空输入、空选区、原值被清空、错误或未知 |
| 同组重复帮助或动作说明 | 有明确成员、相同内容及适用范围时声明一次 | 特殊命令、缺失成员、不同快捷键和独立接收者 |
| 无名容器 | 保留视觉区域及必要层级，省去纯包装行 | 分区标题、滚动入口、模态边界、可操作组 |
| 重复行列字段 | 以真实表头、行键或明确公共字段组织 | 空单元格、跨列、列例外、局部页和列重排 |

保留用户提供的原始大小写、数字精度、负号、单位、换行和有区别的空白。仅在明确适用的比较副本上做规范化。相同显示不能假设相同结构。文本含 `|`、换行、类似编号或 `Actions:` 时应用已有转义规则，避免用户文字伪装成新的目标或命令。

### 示例　同一句话的不同价值

```text
文件 A   11 按钮 删除
文件 B   12 按钮 删除
```

两次“删除”都不能消失。视觉组织应当让模型把 11 和 A、12 和 B 绑定。如果 11 内另有一层被动文字“删除”，可以省去第三次出现。这条规则可同样用于桌面表格和移动端列表。

## 5　分批实现与验收

1. 先让策略在追踪中给出拟议处理，不改变交付。用人工标注核对每个省略理由。
2. 第一批启用确定同源的被动标题和控件内装饰。下一批处理增加识别价值的短文字，再处理公共声明。每批独立跑对照。
3. 对原本要求逐字展示 `Label [n ...]`、`same name on label` 的测试，先查保护的是何种能力。把必要的操作、归属、状态、原值和撤回写成断言，再明确检验应该消失的包装。不要批量更新快照掩盖退化。

回归落点包括 [复合控件](../../../tests/regression/accessibility/test_compound_caption_delivery.py)、[重复文字](../../../tests/regression/accessibility/test_repeated_text_values.py)、[静态文字来源](../../../tests/regression/accessibility/test_static_text_sources.py)、[菜单](../../../tests/regression/accessibility/test_local_menu.py)、[共享字段](../../../tests/regression/accessibility/test_shared_field_delivery.py)、[共享命令](../../../tests/regression/accessibility/test_shared_action_descriptions.py)。

- [x] P2.1 计算器逐项复核 43 个原内联标签，报告保留、自然合入、省略、未决的理由。若无原帧，合成结果和实采缺口分列。[实验记录](experiments.md)
- [x] P2.2 每一类省略均有相邻反例。父名消失、子获得焦点或动作、移出区域、状态改变时可恢复。[回归](../../../tests/regression/accessibility/test_control_display_text.py)
- [x] P2.3 `DEG → RAD → DEG`、复选状态变化、菜单例外和标签改绑在正文及实际更新均可识别。[回归](../../../tests/regression/accessibility/test_control_display_text.py)、[回归](../../../tests/regression/accessibility/test_source_layout.py)
- [x] P2.4 目标、状态、命令、细读、分页和原始绑定无新增损失。保留 `Actions: AXShowMenu` 的自然表达。[实验记录](experiments.md)
- [ ] P2.5 实测 token、首选和累计任务代价。计算器约 30% 是探索目标，不能用来强删余下标签。[实验记录](experiments.md)已含 token。首选和累计任务代价仍待盲测。
- [x] P2.6 不调用完整 Atom 构造器即可验证主体、字段、来源和依赖集合。按[效率实验 E1、E2、E8](efficiency.md)核对正反例，过渡路径的额外构造量列入 P5 清理。[选中集合与取消断点](../../../tests/regression/accessibility/test_display_selection.py)、[工作量](experiments.md)

若出现错目标，先恢复该类来源的独立展示，再检查归属、动作目录、差分和裁剪。保留已证明安全的其他局部规则。

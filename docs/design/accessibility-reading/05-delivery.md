# P5　收拢编号、渲染、差分和性能

[总览与进度](README.md) · 前置 [P2](02-information.md)、[P4](04-layout.md) · 下一步 [发布验收](validation.md)

**目标**是让同一观察的布局、公开引用、完整正文、增量、详情、图像和操作形成一条可验证的链。在相同输入下消除重复计算，确保所有优化只影响所属环节。

**运行位置为 Stage 5。** 读取 Stage 4 已经确定的展示计划，绑定公开引用，按需构造完整 Atom，进行自然排版、差分与交付。本里程碑还负责删除迁移期遗留在 Stage 1–4 的完整展示对象依赖。

## 1　先完成信息取舍，再构造完整 Atom

[compact.rs](../../../computer_use_engine/interaction/read/accessibility/src/compact.rs) 目前先计算 deferred actions、detail policy 与 `plan_atoms`，再用 `atoms.layout_evidence()` 构造几何上下文。部分几何规则会读展示后的状态、动作和槽。直接删除整个 Atom 阶段会破坏已有模板的判断。

**迁移顺序**

1. 枚举 `context.atoms`、`AtomLayoutEvidence`、`layout_evidence()` 及字段调用位置。把各消费方分别归类为理解语义、选择布局、估算行宽或输出展示。
2. 在 P1 的事实和 P3 的来源上提供轻量布局输入。包括角色、字段种类、内容是否为空或多行、原长度或可复用宽度、完整性、独立能力、焦点、选区、保护及声明约束。只在确需比较内容时借用原文。
3. 依次替换 [控件判断](../../../computer_use_engine/interaction/read/accessibility/src/geometric/structure/records.rs)、[模板](../../../computer_use_engine/interaction/read/accessibility/src/geometric/templates.rs) 和 [记录内容](../../../computer_use_engine/interaction/read/accessibility/src/content/record.rs) 中的事实依赖。默认动作省字、角色别名、共享描述开关不再改变真实归属。
4. 将 `policy`、字段、分组、表格代表、共享、片段和覆盖中决定信息去向的逻辑移到 Stage 4。让这些逻辑读取轻量证据，在完整 Atom 创建前确定要展示的主体、字段、共享成员、例外和恢复依赖。按 [P2](02-information.md) 逐项检查必要信息和操作归属。
5. 先迁移 `AtomPlan` 的使用方。需要结构、状态和操作的查询从 Stage 1–4 的事实及计划读取，需要格式化字段的查询才访问 Atom。逐一移除“每个节点都一定有完整 Atom”的假设。未选来源不必有 Atom，已选必要字段缺失仍应触发局部恢复。
6. 将 [plan_atoms](../../../computer_use_engine/interaction/read/accessibility/src/render/atoms.rs) 从遍历全部投影根和子节点改为消费 Stage 4 的有序主体及字段选择集。按本次请求补齐依赖后，才调用所需的 `plan_atom` 和格式化逻辑。纯文字来源直接引用原片段。`finalize_atoms` 只处理已选中的表达，不能依赖它在构造后批量丢弃无用节点。
7. 核查 [accounting](../../../computer_use_engine/interaction/read/accessibility/src/accounting.rs) 的完整性，保留原始引用、动作、槽来源和实际承担者。细读可以按所请求的源对象单独构造。删除已无使用者的旧布局镜像、整树二次遍历和重复构造代码。

**防止“推迟了调用，仍然全部构造”。** 在构造函数和实际消费点分别计数。测试时可给纯布局成员设置构造探针，要求正常首读不为它创建完整 Atom，显式细读仍能取回原始信息。`atoms.len()` 只表示最终保留量，无法证明过程中没有创建后又丢弃。完整方法见[工程效率实施指南第 2 节](efficiency.md)。

### 最终文字的职责

按真实作用域组织区域、行和单元。先让编号、角色、状态和值贴近同一对象，再写明确的命令和必要说明。保持 `Actions: AXShowMenu` 等自然表达，不另设符号字典。按实际宽度选择行内、换行或逐条表达。对用户文字应用已有字段转义。改变行宽只应影响排版，不能转移动作或让相邻记录混淆。

变形测试只改变 `Actions` 的展示方式、字段大小写或行宽。可接受换行和文字差异，不能出现编号转给另一对象、丢命令、角色误判、内容换主或新布局关联。

## 2　让编号和准备复用有效计算

[预览编号](../../../computer_use_engine/interaction/read/numbering/pipeline.py) 会在正式准备前调用 `preview_tokens`。查看 [capture](../../../computer_use_engine/interaction/read/accessibility/src/capture.rs) 的预览选项与 [FFI 正式准备](../../../computer_use_engine/interaction/read/accessibility/src/ffi.rs) 的 `defer_visual_composition`、窗口及局部选项。二者不总是等价，禁止把整个预览结果无条件当作正式结果。

### 2.1 正确性先于复用

1. 以内部 `NodeId` 建不含公开别名的成员、关系和候选顺序。批量 App 读取在固定范围与顺序下处理所有根。先查已有绑定，再给新出现的引用分配编号。
2. 已有编号域沿用 [DisplayReferences](../../../computer_use_engine/interaction/read/numbering/references.py) 及原生分配器。维持预览、已展示引用、其余引用与跨根别名的现有合同。未展示来源仍可被原有查询及详情解析。初次新分配的顺序如需改变，单独评测编号选择和调用方兼容性。
3. 正式计划引用通过映射绑定。不要正则替换可见字符串中的数字。用户文字、表格索引、快捷键、图片号和元素号属于不同域。
4. 如果编号位数影响预算或折行，只在已定归属上重算排版。不得在编号和布局之间反复迭代。编号失败或取消沿用现有清理，已颁发的引用不复用于无关对象。
5. 首个增量只复用两次计算共同的不可变事实、局部候选和稳定顺序。只有观察和选项完全兼容才复用更大的计划。诊断分别记录命中、失配原因及实际避免的计算。

**最终要求。** 对同一不可变捕获、同一根和相同语义输入，编号预览与正式准备合计只做一次完整语义分析、一次完整关系整理和一次完整几何布局。预览需要完整结果时将已验证计划交给正式准备。预览信息不够时仅建立可复用部分，剩余工作在条件齐备后完成。禁止用不同临时编号、不同函数名或两个缓存实例掩盖重复计算。多根、不同模式及失效边界按[工程效率实施指南第 4 节](efficiency.md)分别计数。

### 2.2 复用边界

| 结果 | 最小作用域和依赖 | 重新计算条件 |
|---|---|---|
| 原始字段与几何索引 | 当前不可变 capture、提供者和能力 | 新观察、来源替换、帧内证据版本变化 |
| 关系与布局 | 上项、根、子树、观察范围、区域、方向、影响语义的选项 | 位置、原生关系、窗口范围、能力或布局规则变化 |
| 可见顺序和绑定 | 上项、会话编号域、别名和根顺序 | 会话重启、范围改变、外部引用加入 |
| 正文和详情 | 上项、公开模式、共享选项、窗口及模态上下文、等待字面量、恢复前缀、缩进、注释额度、预算 | 任何实际使用的输入变化 |
| 实收比较 | 输出语义、同一交付流的已送达基线和真实覆盖 | 流、句柄、模式、目标、历史依赖或覆盖不兼容 |

优先把缓存放在捕获或准备对象生命周期内。键只包含该层确实消费的输入。取消、超时和失败的半成品不能充当成功缓存。缓存命中仍执行原预算检查。跨捕获复用默认关闭，后续须证明输入完整等价、失效可靠、容量有界和真实收益。持有布局结果不能无限延长敏感快照的寿命。

## 3　统一正文和差分的含义

### 3.1 必须比较的内容

复用 [结构比较](../../../computer_use_engine/interaction/read/accessibility/src/diff/prepared.rs)、[可见比较](../../../computer_use_engine/interaction/read/accessibility/src/diff/visible.rs) 和 [增量渲染](../../../computer_use_engine/interaction/read/accessibility/src/render/visible_delta.rs)。比较包含原始目标对应关系、语义所有者、角色、重要值、状态、命令和接收者、共享成员与例外、顺序、范围、截断和继续入口。避免用整行文本或整个原始对象的散列独立承担判断。

| 前后变化 | 必须交付 |
|---|---|
| 同一个 `DEG` 变 `RAD` | 所属真实按钮和新的文字 |
| 同名按钮互换标签、外观相同 | 原归属撤回和新归属，必要时补足组上下文 |
| 共享字段中一个成员变例外 | 该成员和新值，原声明适用集合随之更新 |
| 例外恢复为共同值 | 例外撤回，当前适用的共同值可查 |
| 字段从已知变未知、值清空 | 标明变化，不能沿用旧值 |
| 同一行文字从 A 移到 B | 即使拼接后相同，也能区分两项 |
| 本帧只读局部 | 不能把未覆盖的其他行宣布删除 |
| 仅无义包装变化 | 若归属、作用域、定位与可依赖含义均未改变，可省略更新 |
| 位置变化影响图像或点击 | 更新相应视觉证据和定位来源，正文可按实际语义决定是否变化 |

更新中出现 `unchanged` 前必须能证明当前范围的可依赖结果等价。不能证明时交付最小可独立理解的分支或全文。不得把单个分支比较失败扩大为整个读取失败。

### 3.2 基线、预算和历史

在 [差分管线](../../../computer_use_engine/interaction/read/delivery/diff/pipeline.py) 中生成候选，在 [基线发布](../../../computer_use_engine/interaction/read/delivery/baseline/pipeline.py) 中按现有交付确认更新。一次内部准备、追踪、调用 `.text` 或访问详情都不自动代表另一个渠道已经收到。

```text
读到候选 → 检查已有流及其实际覆盖 → 选择全文或增量
         → 执行预算和格式化 → 核对实际送出片段
         → 确认后按该流发布基线
发送前取消 / 失败 / 未送达 → 旧基线保持
部分送达 → 仅确认可证明的完整片段，其他部分保持未知或要求刷新
```

- 同一窗口的不同句柄可能有独立的差分历史。基线键沿用已有流身份和作用域，不能只按应用名或窗口号覆盖。并发组装须防止旧观察覆盖新交付。
- 优先以完整记录截断。引用和所属说明、共享声明和受影响成员、表头和记录必须有共同可恢复的上下文。无法容纳时补最小上下文或明确报告部分覆盖及真实入口。
- SDK 只能确认自身已知的交付。MCP 按实际块记录，客户端检查 `retained` 中更新依赖的前文。若客户端自行裁掉必需基线，由持有裁剪信息的一层保留必要前文、补独立摘要或请求下次全文。不要假设 SDK 能观察任意外部聊天历史。
- 比较时分别计正文、更新、元数据、图片说明和模型真实上下文。防止首读节省被补读、后续增量或过长声明抵消。

## 4　全链特殊路径

| 路径 | 必须保留的行为 | 必测反例 |
|---|---|---|
| App 多窗口 | 当前窗口、阻塞者、各根失败及窗口目录完整性 | 同名窗口、模态切换、非当前窗口失败 |
| 元素局部读、详情 | 指定对象本地含义自足，能查原始来源 | 仅父级曾共享的帮助、正文省略的被动标题 |
| `until_text` | 只用目标实际可见的相关文本匹配，等待沿用调用预算 | 只在提示、别的根、其他控件或跨来源拼接中出现 |
| 文本页和关系页 | 提示对应原对象和真实继续能力，保留页边界与实时顺序 | 中途重排、页面失效、跨平台字符单位 |
| 纯文本、纯图、图文 | 视觉引用、截图、OCR、坐标与其采集帧和变换相符 | 树为空、窗口移动、图像过期、视觉号与元素号同数 |
| 读后操作 | 通过现有公开方法和真实绑定执行，动作收据与观察分开 | 同名行错点、旧目标已替换、已发送但结果延迟、未知结果不重放 |

查看 [观察与别名](../../../computer_use_engine/interaction/read/accessibility/snapshot.py)、[局部准备](../../../computer_use_engine/interaction/read/accessibility/preparation.py)、[页管理](../../../computer_use_engine/interaction/read/pages.py)、[视觉坐标](../../../computer_use_engine/session/image_coordinates.py) 和 [交付预算](../../../computer_use_engine/interaction/read/accessibility/src/delivery_budget.rs)。没有新增原生请求的纯压缩不能改变前台、焦点、窗口、滚动位置、鼠标或剪贴板。

## 5　性能实验与收尾

分别统计冷启动、首帧、原样重读、单项变化、大范围重排、元素读取、差分、详情、图文混合。记录原生往返、读取字节、布局候选数、重建次数、声明数、渲染次数、缓存命中、分配峰值、CPU 与墙钟。只在实测瓶颈形成后推进跨帧复用。典型试验为固定数据，依次启用共享事实、复用候选、延迟字段构造、移除重复预览，每步核对输出与计时。

优先回归 [编号](../../../tests/regression/test_compat_portable_numbering.py)、[快照保留](../../../tests/regression/test_read_snapshot_retention.py)、[观察交付](../../../tests/regression/test_observation_session_delivery.py)、[局部等待](../../../tests/regression/test_element_observe_until.py)、[增量上下文](../../../tests/regression/accessibility/test_read_incremental_context.py)、[视觉绑定](../../../tests/regression/test_visual_read_query_binding.py) 和 [CPU 预算](../../../tests/regression/test_compat_read_cpu_budgets.py)。

- [x] P5.1 动作是否显示与布局归属彻底解耦。旧 `AtomLayoutEvidence` 消费点逐项有结论。[实现记录](implementation.md)
- [x] P5.2 编号、别名、详情、查询、窗口、续页及旧对象全链验证通过。[回归](../../../tests/regression/accessibility/test_numbered_analysis.py)、[实验记录](experiments.md)
- [x] P5.3 完整、局部、变化、撤回、裁剪、取消、重启、交付失败、图文转换通过。[实现记录](implementation.md)、[回归](../../../tests/regression/accessibility/test_retained_delivery.py)
- [x] P5.4 复用只在输入等价时发生，记录 CPU、内存、p95、p99 和避免的重复工作。[实验记录](experiments.md)
- [ ] P5.5 调用方真实历史、模型盲测和原应用操作见证完成。参考客户端实收已复核，盲测与现场操作待补。
- [ ] P5.6 旧判断、重复来源、迁移开关和失效测试已清理，失败可按版本切回。______
- [x] P5.7 已核对 Stage 1–4 无完整 Atom 构造。Stage 5 的选中集合、完整构造与实际消费逐项匹配。正常无裁剪单模板路径没有闲置或重建，复杂路径的额外工作有证据。[构造边界](implementation.md)、[逐源核对](experiments.md)
- [x] P5.8 已跨预览和正式准备汇总每个兼容域的完整构建次数，通过 E6、E7，并在 E8 核对真实送达。[实验记录](experiments.md)

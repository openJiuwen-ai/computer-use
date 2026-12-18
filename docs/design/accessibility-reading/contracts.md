# 数据合同和不变量

[总览与进度](README.md) · 下一步 [P0 基线](00-baseline.md)

本章定义各阶段可以依赖和改变什么。下文的字段组合是逻辑合同，方括号表示集合，可选项允许未知。代码落地优先扩展已有类型、索引和查询，不要求新增同名类、公开接口或复制整棵树。新增传输字段另走协议协商。

## 1　现有调用链与替换位置

以仓库根目录下 `computer_use_engine/interaction/read/` 为 Python 入口，其内 `accessibility/src/` 为公共 Rust 引擎。

| 所属机制 | 先读这些位置 | 当前行为与迁移目标 |
|---|---|---|
| 范围与采集 | [app_read](../../../computer_use_engine/interaction/read/app_read/pipeline.py)、[acquisition](../../../computer_use_engine/interaction/read/acquisition/pipeline.py)、[帧](../../../computer_use_engine/interaction/read/accessibility/frame.py) | 选择应用、窗口或元素，携带能力和预算。固定本次观察边界，布局不重新向设备查询 |
| 原始事实 | [wire_value](../../../computer_use_engine/interaction/read/accessibility/src/wire_value.rs)、[facts/query](../../../computer_use_engine/interaction/read/accessibility/src/facts/query.rs)、[facts](../../../computer_use_engine/interaction/read/accessibility/src/facts.rs) | 验证输入，建立原生对象、字段报告、关系及来源。保留不可解读或未观察的原因 |
| 语义和坐标 | [semantic](../../../computer_use_engine/interaction/read/accessibility/src/semantic.rs)、[capture](../../../computer_use_engine/interaction/read/accessibility/src/capture.rs)、[geometry](../../../computer_use_engine/interaction/read/accessibility/src/geometry.rs) | 生成可遍历语义森林和缓存。保留非树边、可比较范围与不可比较的原因 |
| 预览、换号 | [编号管线](../../../computer_use_engine/interaction/read/numbering/pipeline.py)、[会话编号](../../../computer_use_engine/interaction/read/numbering/references.py)、[编号实现](../../../computer_use_engine/interaction/read/accessibility/src/numbering.rs) | 目前先预览压缩顺序。收敛到一次确定的内部顺序，再通过现有会话所有者分配别名 |
| 公开准备 | [preparation](../../../computer_use_engine/interaction/read/accessibility/preparation.py)、[ffi](../../../computer_use_engine/interaction/read/accessibility/src/ffi.rs)、[compact](../../../computer_use_engine/interaction/read/accessibility/src/compact.rs) | `compact && public_api` 走完整布局，其他组合有独立合同。显式传选项，勿依赖不同层的默认值 |
| 结构和布局 | [projection](../../../computer_use_engine/interaction/read/accessibility/src/projection.rs)、[geometric](../../../computer_use_engine/interaction/read/accessibility/src/geometric.rs) | 当前以 `visible_order()` 建主块，再局部恢复来源。改为完整布局证据、关系候选、视觉组织和独立展示选择 |
| 展示归属 | [content](../../../computer_use_engine/interaction/read/accessibility/src/content.rs)、[collections](../../../computer_use_engine/interaction/read/accessibility/src/collections.rs)、[sharing](../../../computer_use_engine/interaction/read/accessibility/src/sharing.rs)、[disclosure](../../../computer_use_engine/interaction/read/accessibility/src/disclosure.rs) | 让每一项事实有确定的交付位置，避免表格、记录、字段、共享声明争抢同一项 |
| 输出与核对 | [render](../../../computer_use_engine/interaction/read/accessibility/src/render.rs)、[accounting](../../../computer_use_engine/interaction/read/accessibility/src/accounting.rs)、[diff](../../../computer_use_engine/interaction/read/accessibility/src/diff.rs)、[交付](../../../computer_use_engine/interaction/read/delivery/pipeline.py) | 同一份展示计划支持正文、细读、差分、追踪、预算退化。实收另记 |
| 模型实收 | [MCP](../../../interface_adapter/mcp/output.py)、[参考客户端](../../../computer_use_agent/history.py) | 核对实际块、裁剪和历史，不在 SDK 上游假定模型收到了全部输出 |

### 五阶段的读写边界

以[总览](README.md)中的 Stage 1–5 为运行顺序。各阶段拥有自己产生的结论，后续阶段通过源 ID 借用证据。工程上可合并遍历，测试仍应能独立核对以下边界。

| 生产阶段 | 允许写入的结果 | 下游可以查询 | 不允许提前决定 |
|---|---|---|---|
| Stage 1 事实 | 原始字段和质量、身份、操作报告、坐标及几何状态 | 任一已取得来源和未读取的原因 | 不按名称、角色、零宽或视图标志丢弃原始证据 |
| Stage 2 关系 | 明确关系、候选关联、完整性、接收者和结构索引 | 标签的原位、容器边界、非树边、真实操作身份 | 不因归属已知就折叠布局输入，不用展示名称证明原生名称 |
| Stage 3 布局 | 区域、成员、原位、阅读顺序、逻辑归属和冲突 | 视觉单元与真实对象之间的多对多映射 | 不用公开编号、成品文本、完整 Atom 或预估节省量选目标 |
| Stage 4 取舍 | 主体、槽、信息去向、覆盖证明、声明依赖和恢复方式 | 无需格式化即可列出本次计划表达的必要事实 | 不拼成品行、不按输出长度删除必要信息、不分配新的操作身份 |
| Stage 5 交付 | 公开别名映射、所需对象、最终文本、实际覆盖和基线 | 可核对的来源、实收片段和绑定 | 不改写上游的原生事实、动作接收者或布局归属 |

当最终预算迫使某段内容退出时，Stage 5 按 Stage 4 的依赖补齐声明、局部恢复或报告缺口。恢复可请求计划中预留的字段，不能从字符串重新推断目标或重新查询设备。实际操作另由原有输入机制完成。

## 2　身份、范围与生命周期

| 标识 | 有效范围 | 允许用途 | 禁止推断 |
|---|---|---|---|
| 驱动对象标识及其绑定 | 驱动承诺的会话、应用实例、表面及对象生命周期 | 原生事实来源、读后操作、有效性检查 | 同名、同位置或复用同一列表槽就仍是原对象 |
| `NodeId` | 单次采集的稠密索引 | 在同一采集内连接事实、几何、字段、关系、动作 | 跨帧、跨窗口直接比较整数 |
| 布局块 ID | 本次根、计划 | 分组、排序、模板选择 | 当作公开编号、详情地址或动作接收者 |
| 公开编号 / 已绑定 Element | 既有会话编号域和实际绑定 | 用户查找、模型操作、细读、对照 | 缩小或扩大读取范围后按新位置重绑已有对象 |
| 视觉编号、OCR 区域、图像点 | 对应帧、变换和交付图像 | 从交付图像定位 | 自动等同于 AX 引用或跨帧重用 |
| 续页游标 | 颁发时的原对象、关系、观察或实时顺序合同 | 显式继续探查 | 将上一帧的页码当作当前稳定位置 |

会话编号由一个现有所有者维护。尚未交付的编号、已分配的编号、在正文出现的编号、能解析到真实对象的编号是不同集合。换号只改展示映射，不修改事实来源。重新开会话后重复使用整数不表示身份延续。

范围至少区分应用、固定窗口、元素子树、关系页、菜单或临时表面、文本片段、图像。几何推理的分区还要区分显示器或虚拟桌面坐标基准、窗口层次、滚动视口和模态边界。跨范围原生边仍可报告其存在，不能把外部目标收为当前窗口子节点。

## 3　最小内部数据合同

以下逻辑记录以已有 `FactSnapshot` 为底，尽量借用原始字符串、动作目录及字段路径。通过 `NodeId` 或稳定来源键连接，可使用列式数组和稀疏侧表。

```text
Scope       = (session, backend, app-instance?, surface?, root, capture, interval, scope-kind)
Source      = (capture, node, provider-path, occurrence, text-range?, read-status)
NodeFact    = (node, role, native-role?, values[Source], state, coverage, native-order)
Command     = (owner, receiver?, raw-key, semantic-kind?, arguments?, availability, sources)
Geometry    = (node, original?, comparable?, space, transform?, validity, visibility, clipping)
Relation    = (from, kind, to[], source, certainty, completeness, scope)
Unit        = (region, members[], anchor-rects[], primary?, operations[], order, evidence)
Disposition = (source[], owner?, field, destination, reason, scope, recovery?)
DisplayPlan = (ordered-owners[], selected-slots[], dispositions[], dependencies[], alternatives[])
Delivery    = (scope, actual-parts, claims[], omissions[], continuation[], baseline?)
```

- `Source` 要区分同名字段的多次出现、池条目与本次引用该条目的位置。文本片段记录原单位、起点和覆盖范围。详查能定位原文字，不能用渲染后字符长度代替 UTF-16 等平台索引。
- `Command` 保留原生命令、声明对象、真实接收对象或路径、参数和可用性。默认点击、选择、展开、菜单等含义可能不同。区分动作目录未读、完整为空、条目可用性未知和明确不可用。
- `Geometry` 原始框和可比较框分开。一个 `Unit` 可由多个分离的矩形组成，外接框只供粗筛。控件实际命中仍由已有定位机制决定。
- `Relation` 保存关系种类、原生或推断依据、方向、多目标及完整性。推断只能生成布局关系。原生父子树、阅读顺序、标签边和视觉归属各有用途。
- `Disposition` 对应原始事实的此次呈现去向。一个槽可由多个来源组成。一个来源可被多个显式引用，主体只列一次，引用理由可追溯。
- `DisplayPlan` 是 Stage 4 的逻辑产物。每个槽记录所属主体、原字段或片段、作用域、表达形式和必要依赖。可用原索引或范围引用来表示。选择结果独立于完整 Atom 和实际输出字符串。只有 Stage 5 按需求构造格式化字段。
- `Delivery` 分层记录实际送达内容。SDK、MCP 和客户端各自知道的范围不同，未知的后续裁剪不能在前一层伪造成已知。

### 每项信息允许的去向

| 去向 | 最小证据 | 必须检查 |
|---|---|---|
| 正文独立 | 自身是读者要区分的内容、目标或范围 | 引用、角色、状态和所属范围可识别 |
| 行内组成 | 归属明确，源文字融入目标 | 无新动作被隐藏，仍能找回源及变化 |
| 共享声明 | 成员有确定集合，字段语义和值相同 | 成员、例外、范围及撤回可以单独表达 |
| 按需细读 | 不影响当前识别或下一步，且确有可达来源 | 细读返回对应捕获内容，受限字段不被泄露 |
| 省略重复或装饰 | 具有同义覆盖证明，或已证明无新增信息 | 记录覆盖对象或装饰证据，保留原始绑定 |
| 尚未覆盖 | 未读、截断、预算、失败、权限、外部范围 | 标出影响范围，有合法入口才给继续方法 |

这些是待落实的语义分类，不要求同名增加公开字段。旧诊断中的 `unknown` 如实保留。无法证明原因时不能补写“已覆盖”。详情、脱敏和证据保留均服从现有权限与保护策略。

## 4　可检验的不变量

为一份固定范围的已读事实定义 `required`，内容为会影响目标区分、操作、状态、阅读或后续探查的最小断言集合。人工标注的断言独立于当前渲染结果。运行时从动作、关键状态、关系、文字及缺口推导保守近似。

```text
for each observed node in this scope:
    有布局角色或明确未参与原因
    有展示归属或已记录的未覆盖原因
for each required fact:
    可由本次可见声明及适用的已交付上下文正确恢复
    或明确报告本次未覆盖，验收单独记缺口
for each independently actionable target:
    每个可见操作保留原接收者、语义、参数和范围
    仅在详情可见的必要操作计为首读缺失
for each published reference:
    resolve(reference) == originally_bound_object
```

1. **来源守恒。** 每个合并文字、值和状态能回溯到原字段。合并不能把描述升级成当前值，把视觉邻近写成原生标签，或拼出全部来源均未报告的状态。
2. **目标守恒。** 同一视觉单元内不同的按钮、链接、菜单或编辑对象仍可分别选择。可操作父子不得仅凭同框去掉其一。多个控件支持同一动作不代表接收者相同。
3. **边界守恒。** 同名窗口、菜单、列表、表格行列、子树和图像边界不混合。扁平化不会把邻行的状态、说明或错误提示转给当前项。
4. **变化可见。** 新增、撤回、转移目标、改绑标签、状态变化、共享例外和范围缩小，只要会改变可依赖含义，接收者就能识别。仅装饰变化可不打扰用户。
5. **局部可退。** 无几何、方向未知、循环、断边、预算不足、不可比较时可恢复源顺序或分支正文。正式取消、权限错误和传输错误按原合同传播。
6. **顺序稳定。** 有语义顺序时优先保留。等价输入、同一配置不受哈希遍历、内存地址或最后分配的编号影响。跨版本允许新会话初次编号变化，已有绑定不得改变。
7. **无额外副作用。** 纯变换不访问平台、不启动输入、不移动焦点、不读取模型历史以外的私有信息。追踪开关只改变诊断。
8. **有界。** 继承同一预算和取消通道。深树用显式栈，关系图防环。退化不会触发无限补读、重排或重新编号。

## 5　贯穿示例

```text
原生        L: 文本“终端”     C: switch, checked, AXShowMenu
原生关联    C.title = L       L.labels = [C]
几何        L (356,806,58,24) C (762,812,36,16)
布局        同一记录，左侧标题和右侧状态，保留两个位置
交付示意    141 [x] switch 终端 Actions: AXShowMenu
细读        L 的原文字、C 的原状态及各自来源仍分别可查
操作        141 → C，菜单作用于 C
更新        C 关闭时交付 C 的新状态，标签改指 D 时撤回原归属
```

若 L 本身还有链接或菜单，独立引用必须出现在相应位置。若 L 是给多个控件的分组标题，显示标题和成员关系。若标签与列对齐出现冲突，保留原生边，允许展开并说明冲突，禁止静默改绑。

## 6　改动前检查

- [ ] 确定将修正的事实第一次失真在哪个阶段，写出一个正例和一个容易受损的反例。
- [ ] 标明变量的生命周期和作用域，列出会依赖它的查询、细读、差分和操作。
- [ ] 定义缺失时的行为和可观察的回退。缺证据不得升级为公共拒绝条件。
- [ ] 为新增字段或索引说明能力收益、占用及哪条旧逻辑会被删除。
- [ ] 标出该改动所属的 Stage、复用边界、实际构造点和[工程效率计数](efficiency.md)，确认没有引用下游成品来决定上游事实。
- [ ] 将待实现的诊断和现有诊断分开，新增追踪值默认不进入正文。

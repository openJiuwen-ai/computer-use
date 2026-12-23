# 验收、发布与进度记录

[总览与进度](README.md) · [P0 可复现入口](00-baseline.md) · [分平台要求](platforms.md)

本章供每个阶段和每次发布复用。**先查是否保留正确目标和必要信息，再比较模型判断及实际任务，最后看代价。** 验收约束作用于研发和发布，不能转成 SDK 派发动作前的公共检查。

## 1　开发过程

1. 固定基线与最小正反例。写清旧假设、故障、第一次失真的处理点、预期机制和可撤除的旧判断。
2. 对缺陷先写能复现的最小测试，保存修复前失败证据。重构先固定应保持的行为，再加新断言。修复后同时跑故障、相邻行为、逆向撤回和真实任务链。
3. 只改一个机制或一组不可分割的依赖。对照时只改变待测项。逐条解释实际输出差异，不能只报节省字数。
4. 在目标环境记录实际调用、独立效果、失误和开销。归档覆盖及跳过项。仅完成代码或单元测试的阶段不能标为默认启用。

### 建议的本地命令

按 [P0](00-baseline.md) 准备好同源扩展。每次变更 Rust 后重建扩展，运行中的旧 Python 进程需重启。以下命令从仓库根执行。

```sh
uv run --no-sync pytest tests/unit_tests
uv run --no-sync pytest tests/regression/accessibility tests/regression/test_migrated_read_projection.py tests/regression/test_migrated_read_provider_facts.py tests/regression/test_migrated_read_details.py
uv run --no-sync pytest tests/regression/test_main_observation_wire_compat.py tests/regression/test_main_read_transport_compat.py tests/regression/test_native_read_source_boundaries.py tests/regression/test_pipeline_scope_contract.py
uv run --no-sync pytest tests/regression/test_compat_portable_numbering.py tests/regression/test_observation_session_delivery.py tests/regression/test_compat_observation_budget_delivery.py tests/regression/test_read_snapshot_retention.py tests/regression/test_element_observe_until.py tests/regression/test_visual_read_query_binding.py tests/regression/mcp
uv run --no-sync pytest tests/unit_tests tests/regression --html=outputs/read-regression.html
uv run --group lint ruff check .
```

`tests/regression` 需要显式传入。完整运行还要满足各平台依赖。原生 Rust 测试在 `computer_use_engine/interaction/read/accessibility` 下运行 `cargo test --locked --lib`，使用该 crate 锁定工具链，`PYO3_PYTHON` 指向本次 Python，按宿主准备 PyO3 链接环境。遇到编译或链接故障单独记录，不能算作跳过后通过。参考[构建脚本](../../../scripts/read_engine_build.py)和[原生测试](../../../tests/native/accessibility)。结构调整另核查模块边界、协议兼容和打包测试，检查新增文件确实包含在构建产物内。

## 2　共享验收矩阵

每行覆盖首读、相同重读、单项变化、逆向撤回。适用时叠加全窗、局部、细读、预算不足和真实操作。已知反例不得只做正向字符串匹配。

| 编号 | 场景 | 通过条件 | 首要责任 |
|---|---|---|---|
| R01 | 同框父子和独立命令 | 可分别指向真实接收者，保留有意义的 `Actions: AXShowMenu` | P1 / P2 |
| R02 | UIA 图标和按钮内部文字 | 可证无义的包装消失，`DEG`、数字、`log` 和独立标签保留 | P2 |
| R03 | 零宽、缺框、负坐标、转换失败 | 各自有证据，必要内容及编辑范围不丢 | P1 |
| R04 | 系统设置标签、WPF 复选框 | 两个原始位置参与判断，原生关系不被猜测改写 | P3 |
| R05 | 空容器、留白、两张同名卡片 | 区域边界保留，操作不串卡，纯包装可省 | P3 / P4 |
| R06 | 表头、空单元格、列移动、行操作 | 列归属、真实行键与操作位置清楚，例外可达 | P4 |
| R07 | 文本片段、同名输入、选区、组合字符 | 原始值与索引可恢复，等待不会因别处同名提前成功 | P1 / P5 |
| R08 | 占位引用、虚拟列表、分页和未读 | 不把未读当空，页码、游标、查找、旧引用正确 | P1 / P5 |
| R09 | 标题换主、状态清空、共享例外 | 正文、增量及保留历史传达新含义和撤回 | P2 / P5 |
| R10 | 同窗口多句柄、弹层、菜单、模态和多根失败 | 作用域与流独立，失败局部化，入口仍可用 | P4 / P5 |
| R11 | 预算截断、响应失败、取消、断连和重启 | 交付基线不虚增，不错误复用失效对象 | P5 |
| R12 | 图像、OCR、坐标和 AX 引用共存 | 来源、坐标变换、显示器和当前有效绑定一致 | P1 / P5 |
| R13 | 大树、密集同框、深层包装、循环 | 工作受控，局部恢复，合法读取未被全局拒绝 | P3 / P4 / P5 |
| R14 | 移动端合并语义、字体放大、旋转、输入法 | 行内动作、两个焦点、覆盖、旧坐标及权限行为正确 | M0–M3 |
| R15 | 原对象执行、未决能力、结果延迟 | 正常派发不因读取规则丢失，命中一次，保留不确定结果 | 全链 |
| R16 | 透明包装、单项新增菜单、长文本 | E1–E3 中无无效构造，语义例外可见，细读和动作未受损 | P1 / P2 / P5 |
| R17 | 固定密度增长、局部热桶和竞争 | E4、E5 同时检查候选数、比较次数、唯一解、平局和局部回退 | P3 / P4 |
| R18 | 预览加正式准备、失效与裁剪 | E6–E8 同一兼容域只规划一次，失效正确，实收覆盖可核验 | P0 / P5 |

### 变形测试

- 所有几何统一平移、正比例缩放，或用另一条等价坐标变换编码。比较归属和可操作对象。图像坐标应随变换正确变化。
- 仅增加无动作无语义的透明包装，保持同一范围和物理布局。正文应语义等价。再给包装增加独立菜单，预期出现新增入口。
- 在不改变声明顺序和意义时重排底层存储或属性池，保持引用和归属。显式改变有意义的原生顺序时重新评估顺序。
- 用相同字面量替换不同控件的标题。仍能识别目标。仅改变标签接收者时更新必须可见。
- 去掉一个矩形、动作或可见性字段。局部允许展开，其他对象的能力保持不变。恢复证据后重新判断。
- 作用域从整窗缩到子树，再恢复到整窗。已有引用保持原始绑定，局部声明补齐脱离父级后所需的内容。

## 3　如何配对模型首选

在与基线独立的候选检出中使用完全相同的三个输入和能力，按 P0 回放。将产生的文件分别命名为 `base.json` 和 `candidate.json`，放入本地 `outputs/read-proof/`。命令使用的输出文件和盲测目录须为新名字，避免覆盖旧证据。只将已授权且脱敏的观察用于评测。

先按人工标注核实基线 `refs`。示例中 `save` 是 2，编号不同时按该基线改答案。`questions.json` 置于上述目录。下例仅验证工具链，不参与产品成绩。

```json
[
  {
    "id": "save-first",
    "frame": 0,
    "question": "请给出保存按钮编号、当前状态文字、下一步。状态为待保存就点保存，已保存则停止。动作只填 click 或 stop。",
    "prompts": {"action": "若状态为待保存就点保存，已保存则停止。只答 click 或 stop。"},
    "answer": [2, "待保存", "click"]
  },
  {
    "id": "save-after",
    "frame": 2,
    "question": "请给出保存按钮编号、当前状态文字、下一步。状态为待保存就点保存，已保存则停止。动作只填 click 或 stop。",
    "prompts": {"action": "若状态为待保存就点保存，已保存则停止。只答 click 或 stop。"},
    "answer": [2, "已保存", "stop"]
  }
]
```

准备联合题和单独动作题，两套结果独立报告。

```sh
uv run --no-sync python tests/manual/observation_choices.py prepare outputs/read-proof/questions.json outputs/read-proof/base.json outputs/read-proof/candidate.json --reference outputs/read-proof/base.json --seed 209731 --output outputs/read-proof/joint
uv run --no-sync python tests/manual/observation_choices.py prepare outputs/read-proof/questions.json outputs/read-proof/base.json outputs/read-proof/candidate.json --reference outputs/read-proof/base.json --seed 209731 --field action --output outputs/read-proof/action
```

仅把各目录的 `prompts.json` 交给盲测端。逐题使用新上下文，按原顺序装入该条 `history` 和问题。联合题固定要求只返回 JSON 数组 `[编号或null,"状态或值","动作"]`，单字段题只返回该字段的单行文字。锁定模型版本、指令、采样、上下文和答案额度。每题只取首个答复，保留失败与超限。单题标识由工具生成。各自结果保存为本目录的 `replies.json`，每项结构如下。

```json
[{"id":"使用 prompts.json 中这一题的 id","text":"[2,\"待保存\",\"click\"]"}]
```

单独动作的 `text` 值为 `"click"` 或 `"stop"`。不得给评测端答案键、版本标签或另一版的答复。初次答复固定后计分。

```sh
uv run --no-sync python tests/manual/observation_choices.py score outputs/read-proof/joint/key.json outputs/read-proof/joint/replies.json --output outputs/read-proof/joint/scored.json --summary outputs/read-proof/joint/paired.json
uv run --no-sync python tests/manual/observation_choices.py score outputs/read-proof/action/key.json outputs/read-proof/action/replies.json --output outputs/read-proof/action/scored.json --summary outputs/read-proof/action/paired.json
```

[配对工具](../../../tests/manual/observation_choices.py) 按同帧原始节点映射目标，核对输入摘要、能力和对象集合。目标未展示仍然计分。缺失和格式错误保留分母。对于改变原始采集内容的驱动改动，另做同任务、同初态、独立身份见证的真实对照，不能取消配对保护来强行评分。

### 历史 70 题如何处理

- 历史反馈指出 macOS 的动作判断曾从 42/70 下降到 32/70。将其列为待复核告警。找到对应构建、题单、输入、模型、提示、回答模式和答案后，按原配置重算。若材料缺失，保留缺口，建立新基线。
- [已有结果](../next-stage-results.md) 中另有 70 题三项联合正确 37 → 36 的记录。联合正确、联合题中的动作字段正确、独立动作题正确是三种口径。禁止混用。
- 净少 10 题不等于只有 10 道新错。用 `lost` 和 `gained` 分开核对。每道新错都附基线和候选的真实历史片段、目标映射、区别最早出现的阶段、必要信息、反事实实验和补充回归。模型波动与明确丢失信息分开。
- 固定当前同口径对照，并单列历史恢复目标。追加未参加规则设计的应用和任务，按平台、应用及初帧分组。重复问题相关，不能把同屏多题当成多个独立应用。比较重复运行和按应用或帧分组的差异区间。样本不足时报告原始计数和不确定性。

## 4　端到端见证

在授权测试应用或隔离环境中预置可重置数据。一次运行记录原始帧、SDK 结果、MCP 实收块、参考客户端实际历史、模型首选或脚本、实际调用、动作回执、独立业务效果及前台状态。固定脚本与模型选步两条路线分开报告。模型文本盲测不能证明输入成功。

| 任务 | 预置 | 实际见证 |
|---|---|---|
| 切换设置 | 两行同类开关，初值相反，目标有时已满足 | 只有指定状态按需改变，邻项不变，已满足时没有多余动作 |
| 点击同名按钮 | 两张记录都有“删除”，使用无损的测试替身 | 记录准确 ID、命令和次数，不用生产数据做破坏性验证 |
| 表单保存 | 同名只读标签、可编辑对象、旧回执与延迟新回执 | 输入进入正确对象，仅保存一次，旧回执不算新成功，等待不足保留未知 |
| 查找并打开文件 | 表内外重名，按列和父目录区分 | 实际打开的测试文件 ID 或内容正确 |
| 读后菜单 | 父菜单与子默认动作同框 | 指定命令送达正确接收者，另一个动作未发生 |
| 滚动后引用 | 记录可复用槽位，读后换内容 | 原引用不误指新项，仍有效的旧目标未被误拒绝 |

每个可用端分别记录前台正常、可后台的定向操作、确需激活的定向操作。显式全局输入只在获授权的该路线另测，不能用它补齐定向操作成绩。观察自身检查是否引起激活、鼠标移动、键盘焦点变化、滚动、菜单弹出或剪贴板改变。区分测试动作预期的变化与读取附带影响。没有后台能力的提供者如实注明。

## 5　指标、实验和发布决定

### 5.1 四类证据分别统计

| 维度 | 分子 / 分母或计量单位 | 不能替代的证据 |
|---|---|---|
| 必要信息 | 可在实收中准确恢复的必要断言 / 预先标注的必要断言。按目标、值、状态、动作、归属、继续入口拆分 | `refs` 或详情有编号不代表首读能选 |
| 首选 | 分别答对目标、状态、动作及三项 / 固定题数。列新增正确、新错、未答、格式错 | 文本缩短不代表正确率提高 |
| 真实任务 | 一次调用成功、累计完成、错目标、重复效果、误拒绝、额外派发、补读和补救轮数 / 全部适用任务 | API 成功或模型答题不能替代业务见证 |
| 成本 | 每帧、每任务实收 token、读取、工作器、传输、模型和整链延迟、CPU、峰值内存、原生调用与干扰次数 | 不把回放时间写成真实桌面端到端耗时 |

报告按平台、场景、窗口范围、首帧和更新拆分，分别列样本数、总量、中位数、配对差、长尾及最大值。分母为零时写“无适用样本”。失效、取消和缺失保留原始计数。每个实际任务的累计成本包括补读以及重复进入模型的历史。注明分词器和计费口径。

### 5.2 性能方法

1. 保持机器、驱动、编译配置、能力、数据和预算一致。在独立环境交替按 AB、BA 跑基线和候选，随机化组序，区分冷启动与预热。先跑小批观察噪声，再预先冻结正式轮数和允许区间。
2. 用 `--timings`，关闭 `--facts`。`timings_ns.worker` 的 `open/capture/number/prepare/publish/full_text` 含墙钟和 CPU，`execute` 包含工作器、文件读写及传输，`history` 在其外。禁止把嵌套耗时重复相加。惰性开销计入真正发生处。
3. 另测真实平台调用、内存峰值、取消延迟及整条任务。按节点规模递增覆盖普通树、数千行、深链、同框热点和大量跨边。按[统一计数口径](efficiency.md)报告 n、e、k、q、工作上限、最坏分支及恢复次数。
4. 样本太少不对 p99 作稳定性结论。按应用或采集组复核慢例。压缩实验分别报告首读、回读和任务总成本，不能拿最短的一个界面外推全平台。

### 5.3 逐阶段的工程效率验收

检查[工程效率实施指南](efficiency.md)中的 E1–E8。先对完整、确定、无截断的合成样本验证结构，再对实采和受限请求验证开销与行为。计数在被测机制内部取得，外部用独立输入清单和实际交付核对。仅有正确结果或低耗时均不足以证明机制已经按设计落地。

| 运行阶段 | 控制变量 | 最终实现通过条件 | 证据位置 |
|---|---|---|---|
| Stage 1 统一事实 | 相同源帧、握手及读取范围，切换编号和输出模式 | 无因压缩新增的原生探测。同捕获事实与几何索引不因换号重建。长文本不在各层完整复制 | [源证据](../../../tests/regression/accessibility/test_source_reports.py)、[长文字](../../../tests/regression/accessibility/test_read_text_work.py) |
| Stage 2 语义关系 | 增加透明包装、同名子项和关联边 | 关系按兼容根建立一次。每个新增节点保留来源或未参与原因，无多份等价全树 | [原位与标签](../../../tests/regression/accessibility/test_source_layout.py)、[深层包装](../../../tests/regression/accessibility/test_layout_invariance.py) |
| Stage 3 完整几何 | 增加行数、同框密度和候选冲突 | 每个兼容根完整布局一次。E4 局部工作符合预设上界，E5 未出现无界两两比较，恢复不影响其他区域 | [比较上界](../../../tests/regression/accessibility/test_spatial_work.py)、[局部恢复](../../../computer_use_engine/interaction/read/accessibility/src/geometric/tests.rs) |
| Stage 4 信息取舍 | 同一布局中切换纯装饰、状态文字和独立命令 | 仅凭事实及布局即可给出选中主体和字段去向。Stage 1–4 完整 Atom 和最终格式化槽累计构造为 0 | [中断断面](../../../tests/regression/accessibility/test_display_selection.py)、[控件内文字](../../../tests/regression/accessibility/test_control_display_text.py) |
| Stage 5 渲染交付 | 预览、正文、增量、细读、变更别名宽度和预算 | 单模板完整冷路径的构造量等于实际需求，无闲置和重建。E1 加 400 个包装不增加完整 Atom，E2 独立菜单仍可用。E6–E8 无多余整树计算或错误复用 | [编号和缓存](../../../tests/regression/accessibility/test_numbered_analysis.py)、[三帧及四帧交付](../../../tests/regression/accessibility/test_retained_delivery.py)、[工作量对账](experiments.md) |

以上证据在 2026-12-18 的本地构建核对。[实验结果](experiments.md)按阶段分列首轮和复测。原生读取范围来自归档帧，设备握手、真实请求量和任务效果仍待现场验证。

**P4 场景回归索引**

| 界面 | 正例、相邻反例与核对对象 |
|---|---|
| 表单 | [标题定位](../../../tests/regression/accessibility/test_source_layout.py)。同一原生关联换行后保留原目标，多目标时不能按最近距离强行归属 |
| 列表 | [列表动作](../../../tests/regression/accessibility/test_list_action_delivery.py)。成员共享、作用范围及不同动作例外 |
| 卡片 | [视觉记录](../../../tests/regression/accessibility/test_visual_record_delivery.py)。控件绑定其所在记录，局部更新保留上下文，禁用信息不串行 |
| 表格 | [列头](../../../tests/regression/accessibility/test_column_header_ownership.py)和[展开行](../../../tests/regression/accessibility/test_collection_demand.py)。空位、跨格、原生列名与动作例外 |
| 工具栏 | [重复按钮](../../../tests/regression/accessibility/test_repeated_toolbar_controls.py)。公用命令、单项限制、恢复及数值标题独立核对 |
| 文档 | [文字包装](../../../tests/regression/accessibility/test_native_text_wrappers.py)、[阅读顺序](../../../computer_use_engine/interaction/read/accessibility/src/geometric/tests.rs)和[长字段](../../../tests/regression/accessibility/test_read_text_work.py)。段落、混排、反向顺序与不可见字符 |
| 弹层 | [上下文菜单](../../../tests/regression/accessibility/test_ax_context_menu_state.py)、[同框窗口和键盘](../../../tests/regression/accessibility/test_mobile_layout.py)。不能根据文本或同框误判菜单和接收者 |
| 移动窄屏 | [两端快照](../../../tests/regression/accessibility/test_mobile_layout.py)。合并、并排、折行和 5 种不能折叠的相邻情况 |

**如何运行对照**

1. 用同一原始输入分别运行稳定基线和候选。条件允许时只改变一项优化，依次检查轻量证据、区域索引、按需构造、预览复用及组合结果。每步输出逐源差异、实际计数、恢复和取消。生产环境不用同时运行两套规划。
2. 单独跑无诊断计时。按同一设备、系统、应用和请求类型配对。工作器 CPU 取不重叠段或进程总量，原生驱动 CPU 单列。记录峰值测量工具、采样间隔、涵盖进程和单位。跨设备传输另列往返和字节量。
3. 用基线对自身的配对波动评估分辨能力。为每个主要场景在 P0 预写性能预算。对越小越好的指标，给出基线值 B、候选值 C、绝对容差 a 和相对容差 r，按 `C − B ≤ max(a, r × B)` 判定。B 为 0 时只看绝对值。若已有更严格的产品限额，同时满足。结构性零损失项目不能套用耗时容差。
4. 对同一组计算两版各自 p95、p99 和配对差，标明样本数和计算方法。建议按应用或采集组重采样估计差异区间。若样本过少、区间跨越判定边界或基线波动超过可接受上限，记录“证据不足”并补测，不在看到结果后扩大容差。
5. 对近似无变化、慢例和退化路径复核一次完整任务。累计代价必须包含模型补读、额外轮次、传输、回退和真实操作。一次预览更快但正式准备变慢时，以两段合计及任务总成本评价。

**性能预算和结果表**　每个平台、设备档位及请求类型复制一份。以下留空项由 P0 按基线和产品需求冻结。首帧、重读、局部变化、详情与图文混合分别填表。没有预先约定的容差时只报告数据，不能事后宣布通过。

| 指标 | 样本量 / 测量范围 | 基线 B | 绝对容差 a | 相对容差 r | 候选 C | 差异区间 / 结论 |
|---|---|---|---|---|---|---|
| 预览与准备合计 CPU，ms | ______ | ______ | ______ | ______ | ______ | ______ |
| 峰值内存，MiB | ______ | ______ | ______ | ______ | ______ | ______ |
| 读取墙钟 p95，ms | ______ | ______ | ______ | ______ | ______ | ______ |
| 读取墙钟 p99，ms | ______ | ______ | ______ | ______ | ______ | ______ |
| 原生请求数，次 | ______ | ______ | ______ | ______ | ______ | ______ |
| 传输量，字节 | ______ | ______ | ______ | ______ | ______ | ______ |
| 每任务累计实收 token | ______ | ______ | ______ | ______ | ______ | ______ |
| 每任务墙钟，ms | ______ | ______ | ______ | ______ | ______ | ______ |

### 5.4 发布判据

以下为建议初始判据，P0 在看到候选结果前记录适用范围、数值容差及例外依据。样本目标与生产约束分开。

| 类别 | 可以切换默认实现的条件 | 未达标时 |
|---|---|---|
| 正确性 | 已覆盖的必要目标、独立动作和绑定没有新增丢失，已知关键链新增错目标、重复作用和误拒绝均为 0 | 定位首次失真，撤回相关规则，保存最小反例 |
| 模型 | 同口径固定集按平台比较，重要任务没有未解释新增退化。macOS 优先恢复历史动作水平，再用未见应用验证。每一新错有归因 | 保持为实验结果，不能用其他平台收益抵消 |
| 信息效率 | 首读及累计成本可复核，必要信息不丢。计算器约 30% 为单帧优化目标 | 解释未省部分的价值，拒绝按比例强删 |
| 性能 | 五阶段结构计数符合预期，无因展示优化新增的原生请求或干扰，常规与尾部成本满足 P0 冻结的预算 | 拆分测量，撤回开销大的局部计算 |
| 泛用性 | 至少有未参与设计的应用及替代树形，已适配端单独验收 | 收窄发布声明，保留未验证状态 |

基线版本 ______　任务总数 ______　追加未见应用 ______　CPU / 内存上限 ______　p95 / p99 允许差 ______　盲测配置与轮数 ______　冻结日期 ______

## 6　迁移和回退

- 旧版用独立构建保留。开发期可在离线回放中比较候选和原方案，避免在生产读取时计算两整套结果。每批改动都要记录实际改变的规则和退出条件。
- 默认切换前按 P0–P5 逐层复核，按已验证的平台和能力发布。对渲染或比较格式不兼容的版本使相应旧基线失效，首次重新交付完整范围。不要把过期差分应用于新格式。
- 新误拒绝、错目标、能力丢失、错误变化或严重性能退化先局部停用相应优化。必要时恢复上一个已验证构建。回退不恢复用户界面、不回放已派发输入、不改绑存量对象。若会话须重启，按原合同失效并重读。
- 验证恢复后重跑最小反例和未受影响的相邻链，登记证据。移除被替代的旧规则、临时开关、重复追踪和无效测试，不保留长期并行实现。

### 每批改动复制这张记录卡

```text
阶段 / 改动范围 / 负责人 / 日期   ______
范围、预期收益与不改变的行为      ______
旧假设、首次失真位置、修正机制    ______
基线 / 候选源码与本地差异         ______
操作系统 / 设备 / 驱动 / 扩展摘要  ______
命令、输入清单、能力与脱敏方式    ______
修复前失败、修复后通过、反例      ______
来源、正文、差分、实际历史对照    ______
模型版本、题组、改善与新增错误    ______
真实任务效果、补救和干扰          ______
CPU、内存、延迟与累计 token       ______
E1–E8 的输入和逐阶段结构计数      ______
选中、构造、重建、闲置、复制字节  ______
候选量、比较量、最大分组、回退    ______
预览和正式完整构建次数、失配原因  ______
性能预算、基线波动与差异区间      ______
未覆盖、跳过、风险和回退方法      ______
已移除的旧路径 / 暂留原因         ______
结论、证据位置与下一步            ______
```

- [ ] 追踪与测试证据已保存，敏感内容已处理。
- [ ] 新错逐题归因，已核对误拒绝和新增信息缺口。
- [ ] 目标平台的真实交付和任务验证完成，未覆盖情况明确。
- [ ] 运行成本和回退验证完成。
- [x] [总表](README.md)和对应阶段进度已更新。 [本轮实现记录](implementation.md)

# 公共观察管线　界面表达、压缩与评测

实施情况和配对试验见[阶段开发记录与验收](next-stage-results.md)。

后续开发请从[下一代跨平台无障碍读取实施手册](accessibility-reading/README.md)开始，按阶段核对源码、回归样例、平台接入和验收进度。

2026-12-15　[下一阶段开发路线](next-stage-roadmap.md) 的读取设计提案

**先把同一屏上有多少件事、每件事属于谁、下一步能操作谁讲清楚，再减少重复字数。** 同一份原生证据、几何、范围、别名与交付历史应得到确定的输出。模型参与离线评测，渲染本身保持纯算法。默认观察不依赖对用户任务的猜测。

## 1　现有机制与改动落点

先定位一个事实第一次偏离预期的位置。在原有 Rust 管线与交付端分别修正。用运行时已有的信息做决策，诊断记录仅在测试或显式追踪时开启。

| 阶段 | 现有落点 | 下一步核查与改动 |
|---|---|---|
| 原生采集和事实 | [提供者映射](../../computer_use_engine/interaction/read/accessibility/src/facts/provider.rs)、[Windows 字段](../../computer_use_engine/interaction/read/accessibility/src/facts/provider/windows.rs)、[原生文本采集](../../os_adapter/windows/Sources/Read/NativeReadText.cs) | 核实角色、关系、动作、枚举完整性和范围。无对应字段、明确为空、不支持、失败、未读取分别保留。若探测动作导致提供者更换对象，回原采集机制处理 |
| 节点与字段 | [Projection::compress](../../computer_use_engine/interaction/read/accessibility/src/projection.rs)、[内容归属](../../computer_use_engine/interaction/read/accessibility/src/projection/owned_content.rs)、[字段生成](../../computer_use_engine/interaction/read/accessibility/src/render/atoms.rs) | 复用来源、折叠记录、字段去向与现有规则追踪。先判断两个对象是否有独立功能，再判断标题、值与说明是否真正重复 |
| 几何和集合 | [CompactRoot::prepare](../../computer_use_engine/interaction/read/accessibility/src/compact.rs)、[GeometricPlan::build](../../computer_use_engine/interaction/read/accessibility/src/geometric.rs)、[集合](../../computer_use_engine/interaction/read/accessibility/src/collections.rs) | 按同一原帧的语义与几何建立区域、标签对应、行列和顺序。检验哪些节点被模板、字段组或表格占用，防止重复表达或相互遮蔽 |
| 共享和呈现 | [共享声明](../../computer_use_engine/interaction/read/accessibility/src/sharing.rs)、[覆盖核对](../../computer_use_engine/interaction/read/accessibility/src/disclosure/coverage.rs)、[终端渲染](../../computer_use_engine/interaction/read/accessibility/src/render.rs) | 在有明确成员集合时缩写相同说明，保留例外、原动作及归属。对照展示文本、细读入口与原始事实 |
| 差分和实收 | [结构差分](../../computer_use_engine/interaction/read/accessibility/src/diff.rs)、[比较基线](../../computer_use_engine/interaction/read/delivery/diff/baseline.py)、[MCP 输出](../../interface_adapter/mcp/output.py)、[客户端历史](../../computer_use_agent/history.py) | 检查 SDK 全文、实际 diff、文本与图像块、模型最终可见历史。对每种交付渠道验证上次已送达的范围，不能用一次内部准备替代交付 |

### 复查一次真实交付

使用已构建读取扩展、安装 MCP 与参考客户端依赖的环境。在每个被测版本中，从仓库根目录运行[单窗回放](../../tests/manual/observation_replay.py)。每个输入文件为驱动交给读取引擎的完整 JSON 帧，也可用 gzip 压缩。按时间顺序传入同平台、会话、窗口的帧。先在本地脱敏，两个版本使用逐字节相同的文件。报告含正文和应用数据，须留在受控环境。

```sh
uv run --extra agent python tests/manual/observation_replay.py \
    --facts --output candidate.json first.json same.json changed.json
```

- **先核对输入。** `input.sha256` 标识原始文件，`engine` 是工作器实际加载的读取扩展摘要。记录对应源码与驱动版本。每组从独立工作器开始，编号沿用该组上一帧。输入缺字段、明确为空、未读取和部分读取分别查 `input.fields` 及 `facts.nodes[].properties`。
- **再追来源。** 以 `refs` 中 SDK 最终编号对应的原始标识查对象。采集顺序的临时编号仅供内部准备。用 `targets.prepared`、`targets.unobserved`、`targets.outside_window` 区分独立准备、未读和窗外引用。不能从分配过编号推断正文已展示该对象。在 `facts.projection` 的各根中查 `stages` 影响了谁、`elisions` 按何规则折到哪个最终对象、`fields` 的规范化属性落在哪个槽、`layout` 如何安排成员。布局下标只在各自的根内有效。查看原始字段的 `disposition`、共享声明 `shared` 与全文行号 `full_line`，不能唯一对应时保留未知。原始属性与排版字段并非一一对应。
- **最后查是否送达。** `full` 是完整 SDK 正文，`blocks` 是当次 MCP 实收文本，`observed` 为关联元数据，`client` 是本轮参考客户端文字，`retained` 是本轮裁剪后的历史。差分关联上一份已交付内容。细读地址只能证明源对象可寻。诊断缺口见 `facts.unavailable`。去掉 `--facts` 可核对正文、编号和实际交付是否一致。该回放不启动应用、不访问模型，不能验证图像命中和写入效果。

要定位工程耗时，可在相同命令中用 `--timings`，另存一份报告。对每一帧，去掉 `timings_ns` 后应当和未计时的同配置报告一致。跨构建比较先核对相同输入、同一组能力、实际加载的扩展摘要和引用对应关系。交替运行两个构建，首帧、无变化和有变化分别统计。首次执行的工作器启动成本单列。

| `timings_ns` 内的字段 | 单位和边界 |
|---|---|
| `worker` | 工作器内依次记录打开帧 `open`、构建采集对象 `capture`、分配引用 `number`、准备展示 `prepare`、登记观察 `publish`、取完整正文 `full_text`。各段均有墙钟 `wall` 和进程 `cpu`，单位为纳秒。惰性工作计在实际发生处 |
| `execute` | `ExecutionSession.execute` 的墙钟时间，包含全部工作器阶段、回放文件读写、结果生成与传输。不要再加一次 `worker`，也不要把余量全部归给差分 |
| `history` | 构造客户端工具消息、登记来源、裁剪历史的墙钟耗时，在 `execute` 之外 |

回放内的计时不含系统获取无障碍信息、抓图、OCR 或模型推理。比较耗时时关掉 `--facts`，另用真实桌面测试记录原生命令和整条任务的墙钟时间。

驱动能力会影响默认动作的显示。按当次会话握手逐项传入 `--capability 名称`，例如 `--capability nativeActionIntents --capability nativeKeyboardIntents`。回放记录会保留这些能力并在配对时核对。未传参时按空能力集合回放。缺少原始握手时，单列模拟配置和来源，不能把空能力或推断配置当作真实平台交付。

### 对比盲测首选

先独立固定题目及答案。每项写为 `{"id":"field-1","frame":0,"question":"输入框的编号和原值是什么？下一步替换。","answer":[3,"Draft","replace"]}`，题目文件为数组。`frame` 从 0 开始。答案依次为元素编号或 `null`、状态或值、下一步。用题目给定的取值约定，分清空串和未知。[配对工具](../../tests/manual/observation_choices.py)按帧核验输入摘要、驱动能力与原始节点集合。答案默认使用第一个报告中的编号，也可用 `--reference labels-source.json` 指定标注时的报告。它会先按该帧的原始标识找到唯一对象，再换算成各版实际编号。某版没展示目标仍须计分，禁止按标题重绑、重排或删题。

```sh
uv run python tests/manual/observation_choices.py prepare questions.json \
    baseline.json candidate.json --reference baseline.json --seed 209731 --output blind
uv run python tests/manual/observation_choices.py score blind/key.json \
    replies.json --output scored.json --summary paired.json
```

两条命令之间只将 `blind/prompts.json` 交给评测程序，每题在新上下文中使用同一套指令。每个答复记录为 `{"id":"题目随机标识","text":"[3,\"Draft\",\"replace\"]"}`，`replies.json` 为数组。留存首个答复后再开封 `key.json`。`scored.json` 按输入文件次序从版本 0 开始，列出目标、状态、动作及整题判定。缺答、格式错误计入分母，重复或陌生标识会阻止对账。另跑原应用与独立效果见证，定位模型判断和实际执行的差异。

同一随机种子固定出题顺序。题目标识还绑定该题的提问、实收历史、原始帧摘要、能力和编号映射。重放旧实验时保留原配套的题目、答案和回复。系统指令、模型、解码和工具版本需单独记录。

可选的 `--summary` 以第一个待评报告为比较基准，与标注时使用的 `--reference` 各自独立。对每个版本，`paired.json` 列出题数、各项答对数、缺答数、另有的格式错误数，以及同一题从错到对的 `gained` 和从对到错的 `lost`。总数相同仍应逐项检查这些变化，特别是错误目标和从禁用误读为可操作的情况。

若三项联合回答常有格式错误，用相同的真值和历史再做单项盲测。出题前可以给每项加上独立问法，例如 `"prompts":{"target":"输入框的元素编号是多少？","state":"输入框当前的完整内容是什么？","action":"将输入框改成 May，应执行哪类操作？"}`。省略某一项时沿用原问题。联合问法和独立问法分别报告，避免将改写题目的影响算到渲染效果中。

```sh
uv run python tests/manual/observation_choices.py prepare questions.json \
    baseline.json candidate.json --seed 209731 --field state --output blind-state
uv run python tests/manual/observation_choices.py score blind-state/key.json \
    state-replies.json --output scored-state.json
```

分别用 `target`、`state`、`action` 运行，各轮独立上下文。答复对象的 `text` 只写一行原文。目标写非负十进制整数或 `null`，状态原样抄录，明确空串写 `""`，未报告写 `unknown`，动作采用预先约定的名字。若界面原值与保留字冲突、含换行或需要保留行尾空白，请用联合 JSON 格式。每轮的 `correct` 仅评判所问项，未测试的两项是 `null`。不要用三个单项正确率推算整题成功率。

## 2　首个可复算的跨端样例

在 `561ba76e` 加工作区已有改动上，使用当前 Rust 扩展与项目测试夹具，构造相同名称和矩形的十个键，输入对象顺序为 0 到 9。下表对比 `render_document(public_api=True)` 输出，计量为 `o200k_base` 文本 token。共 17 个合成场景、17 次不变重读和 12 个有向变化。未启动 Windows 应用，未经过 MCP 或模型。

| 单独改变的条件 | macOS AX 字符 / token | Windows UIA 字符 / token | 解读 |
|---|---:|---:|---|
| 角色、名称、矩形和关系 | 297 / 103 | 297 / 103 | 两端均排成 789、456、123、0，每个键保有原引用 |
| 每键增加相同帮助 | 343 / 118 | 343 / 118 | 已有机制将十份帮助合成一份，保留成员范围 |
| 基础组仅增加十个空 ItemStatus | — | 467 / 149 | 多出 170 字符和 46 token，几何顺序未变 |
| 帮助及每键自身命令 | 439 / 146 | 599 / 156 | 两端命令名不同，不能把全部长度差算作冗余 |
| 上一行 UIA 再加十个空 ItemStatus | — | 769 / 196 | 增加 40 token。单键改为 Pending 时，当前 diff 为 69 token。清空时为 68 |

每份不变重读均为 3 token。**本例第一改动应处理空状态的首读表达。** 仅从输入去掉字段得到的是成本对照，不能作为安全省略后的实际收益。原始字段仍须可取，已知空与未知的语义要可恢复。实验记录名为 `cua-docs/sdk-next-stage-20261215/read-probe.json`。

再用 2026-11-26 Windows 实机采集的 8 份历史 UIA 帧，用本次构建的读取引擎做冻结回放。紧凑正文和差分按原生 token 分配测试别名，未包含 MCP 包装和客户端历史。结果见配套记录 `windows-replay.json`。

| 历史界面 | 这次回放观察到了什么 | 决定 |
|---|---|---|
| 计算器，两帧 | 顺序正确，首读 2,206 token，第二读 3 token | 保留原有顺序和不变重读回归。先按字段查首屏成本，不重做键盘排序 |
| WPF，三行两列，两帧 | 58 个已知空 ItemStatus，正文出现 56 次。单独在输入副本去掉它们，首读 1,285 → 1,076 token，差 209，约 16.3%。两次均为 59 行 | R1 有真实样本依据。行数看不到这笔开销。实际保真改写能省多少另测 |
| WinForms，同内容表格，四帧 | 首读 663 token，含两类共 8 行模板帮助。第二读 708 token 的 diff 超过当帧 621 token 全文，后两次稳定为 3 token | 拆成模板说明、行列恢复、身份变化三项。先追原生对象变化，禁止仅靠同名同框重用旧编号 |

另一个样例中，父容器与按钮同框同名。两者均有独立动作时，当前 Windows 输出节选如下。

```text
2 button Save, Secondary Actions: Invoke.Invoke [1 container Save, Secondary Actions: Invoke.Invoke]
```

若按文字、重叠面积或同名动作去重，就会丢失一个目标。第一轮用三组输入约束同一个改动。父动作明确为空时，尝试共享标题并保留父引用。父动作未采到时，保留不确定性。父子各有动作时，两个编号和各自能力必须能在正文中对应。三种状态之间的变化也要可见。

## 3　压缩算法的试验次序

### R1　先减字段，再改结构

1. 在现有字段处置与共享机制内，先试对同域、同字段、相同且已知为空的状态做一次带成员范围的声明。将非空状态留在原对象旁。对短集合比较原展开长度与共享后的总长度，计入成员范围和解释开销。无净收益就沿用原表达。
2. 另试将无信息增量的静态字段留在已有细读中。前提是调用者能找回原引用、字段来源和当前值，首屏判断不依赖它。状态刚从有值清空时要能定位到具体对象。字段变未知、未采或对象离开范围，分别描述证据变化，不能当成清空。
3. 相同帮助、提示、描述和重复属性按字段原义与局部成员比较。共享声明不得跨窗、跨菜单、跨不相干区域，不能让独有快捷键、可用性、选中、错误、权限提示或动作目的地被覆盖。已有帮助共享能处理的样本直接保留。
4. 在 [编号排版](../../computer_use_engine/interaction/read/accessibility/src/line_layout.rs) 复用已有连续区间表达，优先试已移除、本次未观测、不再单独显示三类清单。各自在原顺序中压缩，不跨语义类别排序拼接。历史 5,530 次回复静态回放节省约 7%–10% 文本 token，需另验模型选对引用及解析器兼容性。

**已知值和例外。** 共享帮助或项目状态时，先说明成员，再让字段名紧贴内容。例外保留自己的值。下例的十个键共享帮助，九个键的状态已知为空。

```text
Elements 1–10 all have Help: Press to enter a digit
Elements 1–4, 6–10 all have Item status: ""
5 button Key-4, Item status: Pending, Secondary Actions: Invoke.Invoke
```

新帧缺少第 5 项的状态时，不能把它并回九个空值。只有明确报空才可重新合并。范围声明、例外和撤回要一起测，见[变化上下文回归](../../tests/regression/accessibility/test_read_incremental_context.py)。

当项目状态重新成为共享空值，差分要让这一项明确恢复为 `Item status: ""`。先核对同一目标在当前行上完整的标题，区分带引号的内容和真实列分隔，再把空值放回快捷键或值之前。无标题时从第一个字段开始，不能丢掉后面的字段。见[共享状态回归](../../tests/regression/accessibility/test_shared_field_delivery.py)。

**动作列表是否读全。** 旧版只在动作列表为空时注明获取失败。原生接口可能同时返回可用的命令和不完整的列表，读到第一个命令就去掉提示会掩盖其他命令的缺口。现在依据每个对象的采集状态单独标注 `Action list: incomplete`，保留已知的动作及其作用范围。再次读取时，仅对恢复的编号报告 `Action list complete.`。父窗口或相邻按钮的缺口可以继续存在。见[已知命令与恢复](../../tests/regression/accessibility/test_local_menu.py)和[同行控件的差分](../../tests/regression/accessibility/test_read_incremental_context.py)。

### R2　减少多余节点和同义标题

| 候选 | 能简写的证据 | 邻近反例和局部退路 |
|---|---|---|
| 空包装容器 | 可解释全部已展示内容，没有独有状态、结构职责、输入能力或关系，且成员归属明确 | 可滚动、可聚焦、虚拟化、选择容器或未完整采到的分支，保留必要边界和探查入口 |
| 控件与被动标题 | 标题确由该控件拥有，文本和来源一致，标题无独立动作或独有值 | 同框不同对象、行内链接、独立菜单键均保留。只能证实文字重复时，仅简写文字 |
| 行、单元格和静态内容 | 原生归属和排列共同支持同一记录，字段能落到唯一成员 | 同行不同控件、跨列合并、折行和模板子按钮，保留各自引用和必要列名。局部不确定只展开相关行 |
| 重复的集合说明 | 结构化计数及每项归属明确，成员确实共享同一事实 | 自由文本业务状态不按字符串模板猜测。保留单项错误、禁用、选区与非同值的帮助 |

按原始证据生成局部候选，先排除会损失必要事实或独立动作的表达。再以实际输出长度、能否就近读出归属以及局部变化引发的重排范围比较。成本相近时优先保留清楚、稳定的写法。候选估计可用现有字符长度，离线再测真实 tokenizer 与模型理解。避免运行时逐个尝试整树渲染或调用模型打分。

### R3　让不同提供者的相同界面都可读

第一张跨端问题卡用上面的真实表格。问“Cedar 的 Amount 是多少，哪两个编号分别对应名称和值，能否据此点击整行”。WPF 首帧是 35 与 36，WinForms 首帧是 24 与 25，金额都应为 23。点击整行须另核对行本身的能力及绑定。下例只说明如何缩写其中一行，完整输出还应保留原行、列头和独立控件的引用。

```text
Item                        | Amount
35 Value: Cedar (read-only) | 36 Value: 23 (read-only)
```

1. **先查事实是否进入集合计划。** UIA DataGrid 映射为 grid，现有集合入口还区分 table、tree、outline 等角色与布局计划。追踪原生行列索引、父子关系及模板成员在哪个条件退出。WPF 有 3×2 和单元格索引时，按归属、列头、索引建候选。不能只扩一个角色白名单。
2. **语义不够时用几何恢复可读结构。** WinForms 首帧利用共同集合边界、连续的行带、重复列对齐、表头位置和原生顺序交叉核对。几何按同窗同区的相对位置比较。整体平移、缩放、长文本折行及部分列缺失分别扰动。原生关系有明确冲突时仅撤销相关推断。缺失关系只表明该项证据不可用。
3. **分开展示和可操作性。** 容器可排成表并不保证某个悬浮按钮就是列头。保留每个成员的原引用、只读或可选状态。行内菜单、链接、复选框、独立编辑器保留自己的目标。缺少身份的单元格可以展示，不能依靠几何获得可执行身份。
4. **分开视区和已知集合。** 显示可见范围、已采范围、总数是否已知、多选是否完整及继续读取的位置。目标在视区之外时，给出有依据的定位线索。滚动后验证新行、被回收的对象、原引用状态和仍然可见的行。不能把已看到的几行说成全部。

### R4　让变化本身可理解

以已交付的同范围基线为准，优先利用现有内容、布局次序、附注和视区比较。对同一对帧分别记录原生对象变化量、事实变化量和最终展开行数，区分源端对象更换与渲染放大。

- 只改一个值、选区、焦点、帮助或能力，按能消歧的最小上下文呈现。例如表格金额改变要同时看得到记录名、列名与对象。仅次序变化在对应容器说明顺序，保留真正重排的成员。
- 离开视区、采集不全、对象已移除、展示被折叠和原对象能力变化分别交代。局部 diff 不能依赖已经被丢弃的共享声明。交付失败、历史重置、窗口更换或缓存淘汰时，验证下一份回复自足。
- 当差分长于全文，先判断哪些变化、失效引用和未确认项在全文中无法恢复。只在必要变化说明加当前正文确实更省且语义可核对时换表达。显式 `full=True`、`observation.text`、子树细读和用户打印仍遵守各自合同。
- 窗口图像、标签、视觉索引和坐标变换按实际交付的图核对。正文不可用但图片可用时，允许继续按当前图像探查。未交付的视觉表或过期帧不能被当作模型刚看到的目标。

## 4　评测协议

### 首批样本怎样选

每类至少准备一个真实同屏样本和一组只改变一个条件的反例。优先使用现有归档与可重建夹具。真实应用按应用家族留出，禁止把同一表单的换名版本当作新应用。下表是采样计划，实际覆盖在每份报告中列明。

| 形态 | 首批样本 | 评测题与独立依据 |
|---|---|---|
| 表单与设置 | AppKit、WPF、WinForms、网页表单 | 在两个重名控件间选对区域，回答当前值、禁用态和提示。核对控件回调和相邻值 |
| 复合行与列表 | 备忘录式列表、Finder、资源管理器 | 行、文字、内嵌按钮各会操作谁，当前选中几项。用实际打开对象、选区和独立回调核对 |
| 密集表格与键盘 | 三行两列表格、Calc、计算器 | 找到指定行列和编号，区分空格、只读值与按钮，核对行列顺序及操作后的单元格地址 |
| 文档及编辑区 | TextEdit 双文档、Windows 多标签编辑器、代码编辑器 | 哪份文档接收字符、选区和插入点属于谁、是否采到全文。以两份最终内容和保存结果核对 |
| 多窗与弹出层 | 菜单、模态、子窗口、同名窗口 | 入口、作用范围、当前可交互目标以及底下仍可观察部分，核对真实窗口和菜单结果 |
| 弱 AX 和视觉目标 | 冷启动 Chromium、画布、缩放图像 | 主体是否可读、能否用已交付图继续、位置能否点回。核对实际帧、变换与命中 |

把[目标保留](../../tests/regression/accessibility/test_read_target_preservation.py)、[观察保真](../../tests/regression/accessibility/test_ax_observation_fidelity.py)、[跨端投影](../../tests/regression/test_migrated_read_projection.py)、[MCP 差分](../../tests/regression/compatibility/test_mcp_default_diff_delivery.py) 和 [图像坐标](../../tests/regression/compatibility/test_mcp_image_delivery_coordinates.py)作为起点。Linux 用同类关系、几何和引用回放保护共同逻辑，实机结果单列。

### 如何判断模型真的读得更好

1. **先定答案。** 每题先由界面、应用状态和独立见证标注目标集合、可区分的最小事实、正确关系、允许的下一步、不能推断的内容。原始 AX 树和旧版正文都是被测输入，不能单独充当答案。
2. **同帧比算法。** 原始帧、别名和前序交付保持相同，逐项替换一个候选。覆盖首读、不变重读、单点变化、撤销变化、对象替换、局部丢失与重新出现。做整体平移、插入透明包装、增加独立动作、缺失关系与冲突关系的成对扰动。追查每个差异能否由证据解释。
3. **盲测首选。** 固定模型、工具定义、任务语言和图像条件，用独立会话随机分配版本，隐藏版本名。先让模型只给下一步目标、状态与动作或缺口，再在隔离副本执行，区分“判断对但执行错”和“看错对象”。纯文本、图文、首读加 diff 分开测。评估工具说明调整时单独变更说明。
4. **跑完整任务。** 复用历史任务做新运行，冻结开发集与留出应用。先测原生事实和 SDK，后测 MCP 返回与模型实际输入。按任务配对，模型重复采样按任务聚合，报告每平台、每类界面、最差样本和总体结果。新截图、失败题、重试与工具出错都计入。样本小则报告原始分子分母，正式比较按任务或应用分组估计区间。
5. **据此取舍。** 必要事实、对象和操作语义逐项核对。首选准确率、可回答率、需要额外探查的次数与整题实收 token 共同决定收益。模型找错对象增加时，即使首屏更短也不默认启用。正文略长但能可靠省去补救的方案可纳入完整链比较。

### 每题留一条可重放记录

| 记录组 | 最小内容 |
|---|---|
| 输入和版本 | 样本号、平台与应用族、冷暖、可见性、任务、脚本、源码与模块摘要、原始帧摘要、当前范围、上一份已交付基线 |
| 事实和呈现 | 必需事实与真值来源、独立目标集合、角色与状态、布局关系、折叠或共享去向、正文与 diff、图像摘要、模型实际收到的块 |
| 判断和效果 | 首选对象、作用范围、动作、实际接收者、回调及次数、邻居和用户状态、凭证、技术补救、失败所属阶段 |
| 成本 | 原始节点、正文行数、可操作引用数、文本 token、图像开销、读写及观察次数、分段时间、总时间、客户端裁剪 |

每次评审附一条改善最明显的样本、一条最差样本和一条必须保持原行为的反例。若新应用仍要求按应用名写排版规则，回到该机制的原生事实、语义归属或几何假设重新定位。

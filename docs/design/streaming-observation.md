# 流式观察与增量交付

[特性树](../backend-feature-tree.md) · [MCP 指南](../mcp.md) · [源码导览](../../README_CN.md)

## 设计边界

本设计把相邻的两件事一起做，缺一件都会亏：**采集侧常驻化**，**交付侧增量比**。只做前者会放大图片输入，只做后者收益被"每次都要采一遍"吃掉。

改变的部分：读取从"每次新建采集"变为"订阅持续状态、按需取最新一致快照"；返回从"树 + 图整包"变为 `unchanged` / `patch` / `full` 三态。

不变的部分：SDK 与 MCP 的调用形态、目标校验与多路径执行语义、权限模型、元素编号规则。Agent 仍然只发请求，不接收异步推送；观察、判定、裁剪全部在请求内完成。

暂不在范围：移动端后端（另见 [手机触摸](mobile-touch.md)）、事件订阅式回调、跨设备快照。

## 现状与缺口

| 角色 | 已有部件 | 缺口 |
| --- | --- | --- |
| 像素连续采集 | [`WindowStreamFrames`](../../os_adapter/macos/Sources/Capture/WindowStreamFrames.swift) 持有 `latest`，`idle` 复用旧帧；[`WindowPreviewStream`](../../os_adapter/macos/Sources/Capture/WindowPreviewStream.swift) 8 fps | 只服务预览与 picker 授权流，默认读路径仍一次性采集 |
| 树观察 | [`NativeAppObserver`](../../os_adapter/macos/Sources/Read/NativeAppObserver.swift) 用 `AXObserver` 通知 + `Stamp` 版本戳 | 版本戳未参与交付判定，每次读仍全量遍历 |
| 文本交付 | [`baseline_store.py`](../../interface_adapter/mcp/baseline_store.py) 会话基线（有界 + 溢写）、[`delivery/diff`](../../computer_use_engine/interaction/read/delivery/diff) | 无像素基线；判定在生成之后，不在发送之前 |
| 未变化语义 | [`runtime.py`](../../interface_adapter/mcp/runtime.py) 已有"保留一次未变化预览"的处理 | 只覆盖文字树，无统一三态 |

结论：三件原料（帧、树版本、基线）都在，缺的是把它们合成一个**交付判定层**。

## 三层结构

```
producer（常驻采集）
  每窗口一条 SCStream → latest 槽位 → 帧序号 seq
  树：AXObserver 事件标脏 → 需要时惰性重算 → 树版本 ver
        ↓ 同一代快照 snapshot
gate（判定）
  digest = 硬指标 ∪ 软指标
  输出 unchanged / patch / full
        ↓ 按结论裁剪
delivery
  unchanged：一行状态
  patch：树差异 + 变化元素 ref + 变化 bbox
  full：现有全量格式
```

`producer` 不重算整棵树：`AXObserver` 只做**失效标记**，遍历发生在读取时。这是 invalidation + lazy recompute，成本随"变了几次"而不是"读了几次"增长。

## 快照标识

每次交付携带 `snapshot_id`，把"这一帧"和"这一版树"绑在一起：

```text
snapshot = w<窗口号>@<frame_seq>#<tree_ver>
```

仅在 `frame_seq` 与 `tree_ver` 自上次交付以来**都未变化**时判定 `unchanged`。任一前进即 `patch`。这替代当前的近似做法（`mapping` 几何匹配 + `collectionDeadline`），后者保留为流不可用时的退化路径。

## digest 字段

| 级别 | 字段 | 用途 |
| --- | --- | --- |
| 硬指标 | `front_app`、窗口标识与标题、窗口几何、`focus_ref`、`node_count`、结构哈希、滚动位置 | 任一变化必须报 `patch` |
| 软指标 | 缩略灰度签名（如 16×16）、`change_bbox[]` | 只决定"要不要附图"，不单独触发结论 |
| 会话类 | 粘贴焦点、输入法可见、模态层与菜单展开状态 | 命中即 `patch`，且不可被软指标覆盖 |

结构哈希必须**归一化**：排除时钟、进度条、光标、动画与随机化文本，否则每帧都"变化"，`unchanged` 永远不会命中。归一化规则与 `presses` 放在同一处维护，避免两套口径。

## 三态返回

**绝不静默。** 不返回不等于未变化，Agent 会判成失败并重试，成本更高。

```text
unchanged obs=OBS-124 since=OBS-123 at=12:00:03.412 snapshot=w8123@117#44
patch     obs=OBS-125 since=OBS-123 at=12:00:04.190 +3 ~1 -0 focus=ref31
          <树差异行>
          image: bbox=(120,340,260,88) frame=117
full      <现有全量树与截图>
```

决策表：

| digest 情况 | 结论 | 交付 |
| --- | --- | --- |
| 全部相同且在 TTL 内 | `unchanged` | 一行状态，不含树、不含图 |
| 硬指标变化 | `patch` | 树差异 + 受影响 ref；仅在需要时附图 |
| 硬指标相同、软指标变化 | `patch`（图像） | 只给变化 `bbox` 裁剪图，固定 `maxDimension` |
| 无基线、跨窗口/应用、TTL 到期、失效 | `full` | 全量树 + 全图 |

图像默认不是交付的一部分。只有"结构差异为空但有像素差异"（画布、游戏、图片内容）或"结构异常无法定位"时附图。同一 `frame_seq` 只交付一次，重复请求回引用而不是重发。

## ref 契约

- ref 生命周期等于窗口会话；窗口重开、应用重启、picker 重新授权产生新代际，旧 ref 一律失效。
- 差异只允许引用仍存在的 ref；消失的元素必须显式标记 `-`，不得静默省略。
- [`numbering/passes`](../../computer_use_engine/interaction/read/numbering/passes) 中的编号绑定与历史快照规则需复核：若 ref 在重算后重排，diff 无意义，本设计不成立。

## 失效与 TTL

强制 `full` 的情形：窗口关闭或新建、应用退出、几何变化（resize / DPI / 缩放）、stream 停止或配置变更、会话 reset、基线溢写淘汰。

即使无变化，超过 TTL（默认 30 s，可配置）也强制一次 `full`，防止基线漂移与假阴性累积。

## 保守策略

假阴性（说没变其实变了）会导致错误点击，代价远高于多发一次图。临界情形一律判 `patch`：

- 版本戳缺失、事件回调中断、流刚重建的第一帧 → `full`
- 结构哈希可比性存疑（树结构不完整、目录部分缺失）→ `patch`
- 软指标冲突但硬指标相同 → `patch`（图像），不判 `unchanged`

## 成本与配额

| 项 | 预算 |
| --- | --- |
| 常驻流 | 每会话按窗口数上限，闲置超时关闭；复用 [`reuseStartedStream`](../../os_adapter/macos/Sources/Capture/WindowSharing.swift) |
| 内存 | 每窗口约 `宽 × 高 × 4` 字节（常驻 `CVPixelBuffer`），随订阅窗口数线性增长 |
| 等帧上界 | 8 fps 下最坏约 125 ms；提高帧率与成本线性，通常不是优选 |
| 单槽限制 | 只保留最新帧会丢失瞬时状态，轨迹类任务需 ring buffer，另行设计 |

## 与现有模块的对接点

| 层 | 位置 | 动作 |
| --- | --- | --- |
| 采集 | `WindowStreamFrames`、`WindowSharing` | 暴露 `frame_seq` 与 `idle`，供判定层读取 |
| 采集 | `NativeAppObserver` | 暴露 `Stamp` 作为 `tree_ver` |
| 判定 | 新增门（Python） | 消费 digest，产出三态；不改变 `delivery/diff` 的内部格式 |
| 交付 | `baseline_store.py`、`output.py` | 基线新增像素摘要字段；三态复用现有差异渲染 |
| 适配 | `interface_adapter/mcp` | 老客户端不具备三态理解时回落 `full` |

## 实测：延迟与成本分账

在 Finder（153 元素）与豆包工作（487 元素）上各测 5 次，只读，不改运行时代码。方法见 [`read_latency_breakdown.py`](../../experiments/read_latency_breakdown.py) 与 [`native_roundtrips.py`](../../experiments/native_roundtrips.py)。

| 视图 | Finder | 豆包工作 |
| --- | --- | --- |
| `view="tree"` | 1209 ms | 1181 ms |
| `view="image"` | 253 ms | 212 ms |
| `view="both"`（MCP 默认 `visual="never"`） | 1264 ms | 1247 ms |
| `view="both"` + `visual="auto"` | 3009 ms | 2399 ms |

一次读取共 22 次驱动往返，其中 6 次 `inspect` 占 81–88%：

| 序号 | 用途 | Finder | 豆包工作 |
| --- | --- | --- | --- |
| 2 | `applications` 枚举全部应用 | 293 ms | 254 ms |
| 6 | `surfaces` 列出窗口面 | 172 ms | 112 ms |
| 9 | `nodes` scope0 根树（含长串 AX 字段） | **818 ms** | **797 ms** |
| 13 | `roots` | 2 ms | 2 ms |
| 16 | `nodes` scope2 局部子树 | 33 ms | 25 ms |
| 20 | `surfaces` 重复查询同一应用 | 161 ms | 89 ms |

由此得到四条约束本设计的结论：

1. **延迟随元素数上升，但方差很大**：合并 PR117 前，153 与 487 元素的总耗时几乎相同，看似与规模无关；合并后 75 / 487 / 745 三点呈近似线性（`both` 约 0.7–1.8 s），但 153 节点那次 1.2 s 明显偏离趋势。结论修正为：**固定开销占大头，规模开销随窗口放大**，且单次测量不可信，必须取 p50。
2. **截图不是瓶颈**：`both` 仅比 `tree` 多 55–65 ms，同一次窗口捕获同时产出树与图。图像侧裁剪与去重**只省 token，不省时间**，不应计入延迟收益。
3. **事件流的目标只是第 9 次 `nodes` 那 0.8 s**。这是唯一需要"常驻状态替代同步遍历"的一段。
4. **另有约 0.45 s 属于纯浪费**（第 2、20 次），与本设计无关，可在不引入事件流的前提下独立消除；本设计暂不改动，以免混淆收益归因。

`visual="auto"` 会让延迟翻倍，因为它先跑树探测再跑一次 `both`；MCP 侧默认 `never`（[`instructions.py`](../../interface_adapter/mcp/instructions.py)），该开销仅在显式请求 OCR 时出现。

测量局限：进程内拦截 `asyncio.sleep` 未生效（引擎运行在自有循环中），"结算等待"一项未量到，不能据此断言没有等待。

## 分阶段与验收

| 阶段 | 内容 | 验收 |
| --- | --- | --- |
| L0 | 只读探针：统计 read 中硬指标相同的比例 | 得出 `unchanged` 命中率，决定是否继续 |
| L1 | 硬指标 digest + `unchanged` 一行态，不含图 | 任务 token 下降，且无"Agent 误判失败"的重试 |
| L2 | `patch` 差异 + `bbox` 裁剪图，单帧只交付一次 | 图像 token 下降；人工抽样确认未漏变化 |
| L3 | `wait_for_change` 长轮询（有界超时） | 往返次数下降，端到端时延不劣化 |

验收指标：每任务 token、`read` 延迟 p50/p95（基线见上一节：`both` 约 1.25 s）、假阴性率（抽样复核）、退化为 `full` 的比例。延迟验收只认"第 9 次 `nodes` 那段被替代"，不把 0.45 s 浪费计入本设计的收益。

## 开关与回退

Tree Cache 与 Delivery Gate 默认开启，分别用 `COMPUTER_USE_TREE_CACHE=0` 和 `COMPUTER_USE_DELIVERY_GATE=0` 关闭。缓存按驱动提供的新鲜度证据选择路径。

- 有应用级 `appChange` 时按应用代次复用，通常最长 30 秒。
- 缺少应用代次时，支持 `nativeReadEvents` 的驱动可在整窗读取时验证上次的窗口令牌。只有确认无事件才复用，最长 1 秒，命中不续期。缺少令牌或无法确认时重新采集。
- 实验开关 `COMPUTER_USE_TREE_INCREMENTAL=1` 依赖 Tree Cache 和新版 Rust 扩展，将缓存期限限制到 1 秒。仅当事件唯一指向已有叶节点、局部采集只改变值且复查通过时，才发布新快照。来源不明、结构变化或期间出现新事件时回退整窗读取。该开关不改变交付格式。

### 跨平台复用条件

缓存和交付层按驱动能力选择证据，平台差异留在驱动适配层。新增后端应通过同一组能力测试，包括没有已知平台名称的驱动。

开启 `COMPUTER_USE_TREE_FRESHNESS=1` 后，SDK 的普通 tree 读取可以验证上次交付的依据。应用级事件可在查询目录前验证。只有窗口级事件时，先重新查询目录，要求完整目录中唯一窗口及其元数据与上次一致，再验证 Tree Cache 中同一批次的令牌。只接受无事件、无新令牌的超时结果。显式全量读取、截图、多窗口、部分结果和写后关联读取均不走这条窗口回放路径。无法回放时仍可在采集后按文本摘要折叠重复内容。

## 开放问题

1. 单槽之外是否保留"上一帧"用于微观差异，代价是内存翻倍。
2. 轨迹类任务（拖拽、动画校验）是否另建环形缓冲，与单槽并存。
3. 结构哈希归一化清单由谁维护，是否需要与评测共用一份白名单。
4. `wait_for_change` 的 MCP 超时值与客户端重试策略如何协商。

## 实测：macOS 已有树版本，可直接当门钥匙（2026-12-22）

驱动侧 `NativeDesktopState.appObserver`（进程级常驻）为每个 app 保持一条 `Record`，
`Stamp.token = "<incarnation>:<epoch>"`，`epoch` 随 AX 通知自增。它**已经出现在线上了**：
每次 `roots` 回复都带 `appChange`（`NativeDirectory.swift:371` 附近），
Python 侧 `protocol/directory.py` 与 `views/changes.py` 早已解析并比较它。
也就是说，树流式不需要先造版本号，**只需要把它当缓存键**。`wait_for_change` 在 macOS 上
被 `platform != "windows"` 挡住，所以现成的"事件等待"通道用不了，必须自己按 key 命中。

探针 `experiments/tree_version_probe.py`（只读，从 `roots` 回复免费抓 token，与树的归一化哈希对齐）：

| 场景 | token | 树 | 判定 |
|---|---|---|---|
| Finder 连续 6 次空读 | 恒 `:0` | 哈希不变（109 节点） | 可复用 |
| Calculator 输入 `12` 后 | `:0` → `:5` | 24 → 23 节点、内容变 | 令牌前进，安全失效 |
| Finder `make new Finder window` 后 | `:0` → `:33` | 109 → 94 节点 | 令牌前进，安全失效 |

三条结论：

1. **app-root 上的 AX 通知覆盖面窄**：Finder 连续读取期间 epoch 一直为 0（读取本身不会推 epoch），
   一旦真的开窗口就跳到 33。所以 epoch **不是"读了几次"的计数**，确实是变化信号。
2. **能捕获变化，但依赖应用发通知**。Calculator 的 `AXValueChanged` 有效；对 Chromium 这类
   少通知应用仍无保证（历史证据：Chrome 只读到 12 节点还判 unchanged）。因此
   "token 相同"只能是**跳过全树遍历的必要条件，不是充分条件**。
3. 版本读取代价可忽略：`roots` 2 ms，且本来每次读都会调，**不额外增加往返**。

据此确定落点（树侧改造最小化）：缓存键 `(session, application, surface, token)`，
命中即跳过 `nodes` 的 0.8 s 全树遍历并复用已发布的节点；任何写入（input）后整段失效；
未命中或应用属于"弱通知"名单时照旧全量读。图侧门不在本条路径内。

### 第一刀落地：按版本命中，跳过全树遍历（实验分支已实现）

落点只有两处，驱动未改：

- `interaction/read/acquisition/facts/tree_cache.py`：缓存容器，30 s TTL、最多 8 条、
  键 = `(session, token, incarnation, instance, root_window, surface, fields, max_nodes, max_depth, scope_kind, options)`。
- `views/pipeline.py` 在 `collect_resolved` 里把本次目录采集到的 `appChange` 发布到 ContextVar；
  `facts/passes/collect_native_facts.py` 先查缓存，命中就直接返回上批结果是，跳过 `nodes`。
- 三条硬约束：读取写结果（`reading_write_result`）时永不命中；分页/严格窗口读不缓存；写入后 token 必然前进。

开关 `COMPUTER_USE_TREE_CACHE=1`（当前默认开启）。

A/B 实测（同进程先关后开，`experiments/tree_cache_ab.py`）：

| 应用 | 关缓存 p50 | 开缓存 p50 | `nodes` 次数 | 输出文本 |
|---|---|---|---|---|
| Calculator（24 节点） | 422 ms | 139 ms（−67%） | 2 → 0 | 逐字相同 |
| Finder（109 节点） | 391 ms | 154 ms（−61%） | 2 → 0 | 逐字相同 |

守卫验证（Calculator 输入 `7`）：

| 步骤 | `nodes` 次数 | 结果 |
|---|---|---|
| 首次读 | 2 | 全量 |
| 再读 | 0 | 命中，哈希相同 |
| 输入 `7` 后读 | 2 | 令牌前进、自动失效 |
| 紧接着再读 | 0 | 命中新内容，`7` 在树里 |

这说明"常驻记录 + 版本 + 按需取快照"在树上已经跑通，且**省的是 0.8 s 全树遍历**，
不是截图。真正的 token 收益仍需交付门（`unchanged` 不再发树），尚未实现。

### 第二刀落地：交付门（重复观测折成一行 summary）

`interaction/read/delivery/repeat.py`：把本次渲染文本与"同 app、同 view、上一次交付"比对
（只忽略 `native ns` 这类时间证据），完全相同就返回 285 字符左右的 summary，并声明
"引用仍指向同一元素"；30 s 过期、任何真实差异照旧整篇交付。
挂在 `views/pipeline.py` 的 `collect_resolved` 末尾，开关 `COMPUTER_USE_DELIVERY_GATE=1`（默认关）。

实测：

| 场景 | 结果 |
|---|---|
| Calculator 连续读 | 1874 字符 → 285 字符（−85%），第三次仍是 285 |
| 输入 `7` 后 | 自动回到 1878 字符全文，`7` 在树里 |
| 再读一次 | 折回 285 字符 |
| 端到端 `打开计算器算3×4`（2 次，两开关全开） | 2/2 成功，p50 42.0 s，峰值 17.6k / 19.5k |
| 端到端 `Finder→terraria`（2 次） | 2/2 成功，p50 80.2 s；其中一次 21 个读里有 4 个被折成 summary |

更正：上表这一行的"改造前 117.7 s"作废。随后在同一台机器、同一任务上做的 3+3 次 A/B 为：关 52.2 / 99.7 / 61.9 s（p50 61.9），开 58.9 / 85.4 / 95.5 s（p50 85.4），折叠分别触发 1 / 4 / 5 次。端到端耗时被步数与模型时延主导，**未观察到提升，本设计只对单次读取延迟负责**，不承诺端到端提速。

边界也要写清：计算器任务里每次读都真的变了（`3` → `3×`），门一票也没省——
这正是"只在无事发生时省"的应有表现，不是失效。

遗留：`full=True` 的显式请求目前也会被折叠，若上层对话需要整篇树应先判 `full`。

### 评审修复：写后失效与临时不完整批次（2026-12-22）

两条评审意见都指向"token 只是必要条件"这一点，修复分两处，都不改变默认关闭的开关语义。

**写后失效（P1）**：token 只证明"没有通知到达 observer"，不等价于"值没变"。通知注册不全时，
一次写可能既不推进 epoch、也没有自动写后观察，于是写前批次在同 token 下仍然"新鲜"，下一次
显式读取会回退到写前的旧值。修复点在派发输入的边界：`write/request/pipeline.py` 的
`ExecuteNativeWrite` 在 `await engine.execute(...)` 之前调用 `tree_cache.forget_target(plan.target)`，
按 `session + instance` 丢掉该应用的所有保留批次。覆盖两种情况——有自动写后观察（settle 读本来
就不查不写缓存，现在写前批次也已失效）和没有自动写后观察的普通写。`ApplicationBinding`
（安装/启动类目标）没有 `instance`，不参与失效，返回 0。

**临时不完整批次（P2）**：采集可能因预算耗尽、原生超时或暂时枚举不到而少节点。这样的批次仍然
作为本次读取的答案交付，但不允许成为下一次读取的答案——否则缺口会伴随整个代次。判断依据是
driver 自己报告的 `collection_issues()`（`NativeReadCapture.capture` 上的方法）：只要任一条
issue 文本命中 budget / deadline / timeout / exhausted / unread / not collected / incomplete /
still collecting 这类"可能自己好起来"的词，就跳过 `store`。纯枚举边界（例如
`partial native relation: AXChildren`）不算临时，仍然缓存——否则整窗读取基本永远命中不了。

实测（本机，每次读都在同一个代次内）：

| 场景 | 结果 |
|---|---|
| Finder 连续读，开关关 / 开 | p50 464.1 → 252.8 ms，`nodes` 2 → 0，文本逐字相同（4/4） |
| Calculator 连续读，开关关 / 开 | p50 339.6 → 120.2 ms，`nodes` 2 → 0，文本逐字相同（4/4） |
| Calculator 读 → 点 `7` → 再读（开关开） | 两次文本不同（`7` 在树里），未回退旧值 |

说明：本机 Calculator / Finder 会正常发通知，因此 P1 的旧值回退只能在单测里复现（模拟
"token 不推进"的写），真机上测到的是"失效后照常前进"这一侧。

回归用例（`tests/unit_tests/test_tree_generation_cache.py`）：写后同 token 不回退、
写只丢弃本应用、`ApplicationBinding` 不清缓存、预算型缺口的批次不入缓存且第二次读取能补齐、
纯枚举边界仍缓存、派发边界确实调用了失效。

### 第二轮评审修复（2026-12-22，交付门部分）

先落两处不依赖重构的：

* **归一化范围收窄（P3）**：`digest` 不再用 `\d+\.\d+ … native ns` 扫全文，只把
  `historical capture (a–b native ns)` 这一个结构化采集区间换成定值。控件标题里出现
  `Duration 1.0 native ns` 这类文字不再被当成噪声，标题从 `1.0` 变 `2.0` 会照常整篇交付。
  实测 Calculator：连续两次读 1872 → 284 字符；`full=True` 读 1872；随后普通读 284（与
  `full` 那一次的内容相同，属正常折叠）。
* **`full` 读取更新基线（P2）**：`full=True` 仍然绝不折叠，但它交付的文本成为该应用该视图的
  新基线，后续普通读与"调用方最后真正看到的文本"比较。回归 `A → full(B) → A`：第三次读到
  完整的 `A`，不再误报 `Tree: unchanged` 让调用方沿用 `B`。

P2 整批只发布会话初始代次已改为成员级代次（见上节）。

### 交付折叠改挂到交付层：不再替换观察对象（P1 / P2）

反馈里两条最重的意见是同一个根因：折叠时把观察对象换成了包装对象。写后回执按原对象身份
查 `retain_observation_data`，包装之后查到 `None`，回执就把 `partial` 报成 `available`、
窗口状态与候选窗口一起丢失；MCP 侧 `publish()` 已经把原观察交给渲染层，`read_result()` 又
把包装对象当普通返回值输出，客户端多收一段 `RepeatedObservation(…)`；内部 OCR 也读到了被折叠
的短文本（请求次数从 0 变 2）。

改法：折叠只做"交付提示"，不碰对象。`repeat.note(...)` 仍在读流水线里决定这一次要不要折叠
（它知道应用、视图和 `full`），但结果记在按对象身份索引的弱表 `_SUMMARY` 里，
`observation` 原对象原样返回。真正出口只有一个：`session/results.py` 的 `_observation_text`
在打印时查 `repeat.summary_for(observation)`，命中就打印摘要。于是：

* 内部决策、写后回执、OCR、MCP 渲染器用的都是原始结构化观察；
* 对象身份不变，`observation_data` 照常命中；
* MCP 不再收到包装对象，它本来就有一套自己的"已送达基线"差异输出（
  `interface_adapter/mcp/output.py` 的 `ObservationPresenter` / `DeliverySelectionPipeline`），
  不需要我们再折叠一次。

实测（Calculator，`COMPUTER_USE_DELIVERY_GATE=1`）：第一次读打印 1873 字符全文，第二次打印
`Tree: unchanged…` 摘要，而 `second.text` 仍是 1873 字符全文——打印折了，对象没折。

### 第二轮评审修复（2026-12-22，树缓存口径）

* **成员级代次**：一次读取可能重查目录（关闭菜单宿主重采、窗口切换确认、真实变化唤醒刷新），
  这些位置拿到的新目录带着更晚的 `appChange`。此前只在批次开头发布一次代次，重采的成员仍按
  开头那个 token 查缓存，于是"目录已宣告消失的旧树"又被命中，整个窗口正文变成不可用。现在每
  一次目录替换都 `tree_cache.republish(新 appChange)`，之后采集的成员用它自己的代次比较。
* **显式失效的成员跳过旧批次**：`plan.next()` 的第三个返回值 `recollecting` 表示该成员的早先
  捕获已被证据推翻（宿主菜单关闭、窗口 scope 变更）。这条路径用 `tree_cache.forced()` 括住
  `reader.member(...)`，采集阶段就不再读缓存；但它这一轮的采集结果仍写回缓存，成为该代次的新
  答案——否则被推翻的旧批次会一直留在那里等下一个人命中。

实测（同一台机器，各 4 次，全在同一代次内）：

| 场景 | 结果 |
|---|---|
| Finder 连续读，开关关 / 开 | p50 441.2 → 245.5 ms，`nodes` 2 → 0，文本逐字相同（4/4） |
| Calculator 连续读，开关关 / 开 | p50 415.1 → 123.4 ms，`nodes` 2 → 0，文本逐字相同（4/4） |

回归：强制重采不读旧批次但会替换它、`republish` 让代次前进（`test_tree_generation_cache.py`）。
真实菜单关闭路径没有在本机脚本里复现（需要原生菜单抓取窗口），该场景目前只有单测覆盖。

### 端到端：Chrome → baidu.com → 搜 “Jiuwen CUA” → 关 Chrome（2026-12-22）

两个开关默认关，各 3 次，同一台机器、同一端点（DeepSeek-V4.1-Flash-1214），每次运行前
`killall "Google Chrome"` 复位。任务原句：打开 chrome → 进入 baidu.com → 百度一下查询
“Jiuwen CUA” → 关闭 chrome。3/3 都判成功。

| 组 | 耗时 s | 步数 | 输入 token（累计） | 峰值 | 工具耗时合计 |
|---|---|---|---|---|---|
| 关 | 155.6 / 135.4 / 74.2，p50 135.4 | 13 / 12 / 10 | 477,885 / 506,661 / 272,722 | 68.3k / 76.0k / 49.4k | 43.7 / 47.9 / 23.5 s |
| 开 | 115.8 / 94.0 / 103.6，p50 103.6 | 12 / 11 / 11 | 436,775 / 389,354 / 472,446 | 66.1k / 59.5k / 69.9k | 40.7 / 29.8 / 38.3 s |

口径与结论：

* 步数本身不一样（10–13 对 11–12），端到端耗时被模型调用数和端点时延主导；两组工具耗时
  区间重叠（23.5–47.9 s 对 29.8–40.7 s），**没有可复现的端到端提速**。token 中位数 −8.6%，
  均值反而 +3.3%，同样落在噪声里。
* 这符合两刀的触发条件：本次任务每一次读取都紧跟在“点击/输入/导航”之后，页面每次都在变，
  `appChange` 代次每读都变，所以树缓存按设计就是 miss；两次读之间也没有逐字相同的观察，
  交付门自然一次都没折（三组实验日志里 `unchanged` 出现 0 次）。
* 空闲页面上的微基准能看出能力还在：Chrome 停在百度首页、不做任何操作连读 4 次，
  p50 300.9 → 146.9 ms，`nodes` 2 → 0（首读之后），文本逐字相同 4/4。
* 也就是说，收益出现在“同一界面重复确认/轮询”的读，而不是“动作后立刻看结果”的读。
  浏览器任务里后者占绝大多数，这类任务不要期待端到端提速；Finder/Calculator 那种静止界面
  的重复读才拿得到 −45% 到 −70% 的单读延迟。
* 复跑命令：`COMPUTER_USE_TREE_CACHE=1 COMPUTER_USE_DELIVERY_GATE=1 ~/computer-use-runtime/.venv/bin/python
  experiments/calculator_runs.py --runs 3 --app "Google Chrome" --task "打开chrome然后进入baidu.com页面，
  然后百度一下查询“Jiuwen CUA”，然后关闭chrome"`；去掉两个环境变量即为对照组。
* 平台侧行为记录：草稿（WIP）状态下收到的 push 不会起流水线；把 MR 从草稿改成 ready for review
  也不会补跑，必须再来一次非草稿状态下的 push 才会触发。
* 复核：`bab6e79` 之后又在非草稿状态下推了一次，`检查` 页仍为“暂无数据”，MR 级
  `pipeline_info_polling` 一直停在旧运行返回的 `failed`，没有为当前 head 建新运行。
  结论：平台对 fork 侧 MR 只在个别事件上排检查，后续 push 不重排；需要维护者手动重跑。
### 静态检查修复（G.FNM.05 / G.FMT.02）

* `collect_native_facts.py` 的缓存键原来是 12 元组返回，触发 `G.FNM.05（Too many return values in a
  return statement, 12/5）`。改为 `tree_cache.CacheKey`（`NamedTuple`，12 个具名字段），
  `lookup`/`store` 的入参类型同步为 `CacheKey | tuple`，字典键语义不变（`NamedTuple` 仍是元组）。
* `repeat.py` 的 `digest` 单行 125 字符，触发 `G.FMT.02（Line too long, 125/120）`。拆成先归一化再求哈希两行。

# 主流产品 Computer Use 特性树与双向能力对比

调研日期：2026-12-10。本仓库固定基线：`develop@f2e5dcbf2ccd863cb428ef6aed71c74195747d0f`。

本文只研究 **Computer Use（观察并操作图形界面）**：能操作哪台电脑、哪个应用，怎样看界面、点击输入、拖动、与人共用电脑，以及怎样授权、停止和复用操作流程。浏览器专用控制作为相邻能力单列。写代码、生成 PPT、研究报告、一般连接器或任务排程不作为 CU 能力参与比较。

结论来自官方文档、公开插件说明与源码核对，**没有安装竞品进行同题实测**，不评比成功率、速度或可靠性。下文特性树是依据材料归纳的阅读框架，不是厂商原样发布的目录。

## 先看结论

- **看界面、点击和输入已是共同基础。** 拖动、后台操作、无障碍树和分步持按也已在多个产品或执行器中提供，不能用厂商介绍页没列出底层接口，就判断它没有。
- **我们可明确多提供的能力，要写清比较对象。** 相对 DSH 当前原生 provider，我们多覆盖 Linux X11，有内置 OCR 区域/`VisualRef`，并有持按总期限；相对 Kimi 当前公开 Windows 插件，我们提供跨调用持按、看图后再调整的公开接口。详见后面的版本限定对比。
- **我们明确缺少的 CU 体验包括：** 用户演示操作后生成可复用技能、产品内逐应用授权与撤销界面、专用浏览器控制；执行接口还缺自由悬停和通用分步按键。ChatGPT 的 Mac Locked Use 则是另一项运行能力差异。
- **三端统一接口不等于三端效果完全一致。** 我们的 Linux 图像/模拟输入主要限 X11；Windows 普通输入可能占用前台。竞争产品也有类似平台差异，表中逐项保留条件。

## 比较口径与版本

| 标记 | 含义 |
| --- | --- |
| 支持 | 官方明确说明，或本次读取的公开源码/插件合同包含此能力；不等于实测通过。 |
| 有条件 | 能力存在，但受平台、运行模式、权限或目标软件限制。 |
| 未提供 | 指定版本的公开接口/实现未提供该能力，或官方明确不支持；必须限定对象。 |
| 未公开 | 本次官方材料没有说明足以判断的合同；不能当成“不支持”。 |
| 发布转引 | 媒体转载或引用官方公告，但本次未直接取得公告原文；不作为当前底层规格。 |

重点比较 **ChatGPT、Kimi、DSH**：分别提供完整桌面 CU 体验、国内双平台 CU 插件、可核对源码的原生执行器。Claude Code、WorkBuddy、豆包同样保留专项特性树和重要差异。

| 对象 | 本文采用的范围 |
| --- | --- |
| 本仓库 | 固定上述 develop 提交，SDK / MCP / 参考 DeepAgent；以[能力树](../backend-feature-tree.md)与[接口清单](../backend-api-matrix.md)为准。 |
| Claude | Code CLI、Desktop 内的 CU 分开；Anthropic computer-use API 单独讨论。 |
| ChatGPT | 桌面 Work / Codex 均提供的 Computer Use；浏览器扩展、云端浏览器另列，不假设它们共享同一底层实现。 |
| DSH | 官方 DeepSeek Harness `0.2.3-alpha.4`，固定源码 `da0d9842537f4ce472691d53ad9467eaa5a0b0a8`，只把原生 Mac/Windows provider 计入独立对比。 |
| Kimi | Work 的 CU 产品说明；Code 官方 CU 平台说明；Windows `kimi-cu-win` 插件 **0.3.13** 的公开文档。三者不默认逐接口相同。 |
| WorkBuddy / 豆包 | 当前官方 CU、隐私/控制说明及专门教程；需要用历史发布材料补充的内容明确标“转引”。 |

DSH 的外接 Cua Driver、用户把本 SDK 接进 DSH 的方案，不能算作 DSH 原生实现的独立优势。类似地，Claude 的 Linux API 演示环境不等于 Claude Desktop 已支持本机 Linux 控制。[DSH provider 分类][DSH-OVERVIEW]、[Claude Linux 限制][CLAUDE-LINUX]

## 六款产品的 Computer Use 特性树

以下保留调研时用于比较的六个问题：**找应用窗口 → 看界面 → 点击输入 → 拖动调整 → 看执行过程 → 接入运行**。2026-12-11 项目能力树已将拖动归入模拟鼠标，独立桌面单列，并补齐决策与模型交互、编译与经验复用；这里的产品研究栏目用于横向解释差异，不要求与项目维护编号一一对应。授权、人机并用、操作录制放在相关栏目中，不把每个鼠标按钮拆成产品一级特性。

### Claude Code：CLI 与 Desktop 的使用方式不同

```text
Claude 的 Computer Use
├─ 找应用窗口：发现/打开应用，首次使用时取得应用许可
├─ 看界面：读取获准应用/屏幕的截图；CLI 自动缩图
├─ 点击输入：点击、滚动、输入与快捷键，受应用权限等级限制
├─ 拖动调整：产品支持拖动；跨调用持按的产品接口未公开
├─ 看执行过程：会话截图、批准提示、Stop / Esc 停止
└─ 接入运行：CLI 内置 MCP；Desktop 有 Mac 后台模式及应用拒绝清单
```

**平台和模式必须拆开。** CLI 内置 CU 仅 macOS、交互会话；使用屏幕时会隐藏其他应用。Desktop 文档覆盖 Mac/Windows，Mac 15+ 另有后台模式。Linux Desktop beta 官方明确尚无应用/屏幕控制，不能因为 Linux 能运行 Claude Code 就标为 CU 支持。[CLI CU][CLAUDE-CLI]、[Desktop CU][CLAUDE-DESKTOP]、[Linux beta][CLAUDE-LINUX]

**“允许操作”有不同等级。** Desktop 把应用分成只看、只点、完整访问；浏览器和部分高影响应用不能直接按普通桌面应用任意输入。Mac 后台模式锁屏后可继续看已获准应用，直到显示器休眠，但不能继续点击/键入。这不同于后文 ChatGPT 的 Locked Use。[应用分级][CLAUDE-DESKTOP]、[产品 CU 帮助][CLAUDE-HELP]

**特别纠正 held drag 的比较：** Anthropic 当前公开 API 已有独立的 `left_mouse_down`、`mouse_move`、`screenshot`、`left_mouse_up`。参考执行器按下后可以返回截图而不松开，因此能构造“看图后再移动”的循环。不能写“Claude 只有一次性拖动”；也不能反推 Code 产品公开了与本 SDK 相同的手势状态和期限接口。[API 动作][CLAUDE-API]、[官方参考执行器][CLAUDE-DEMO]

### ChatGPT：把电脑操作、人类控制与流程复用一起交付

```text
ChatGPT 桌面 Computer Use
├─ 找应用窗口：指定应用/流程，逐应用允许并可撤销
├─ 看界面：获准窗口、截图；Appshots 可附带窗口图像和可用文本
├─ 点击输入：操作窗口、菜单、键盘和剪贴板
├─ 拖动调整：底层动作及跨调用持按合同未在产品文档完整公开
├─ 看执行过程：Mac 画中画预览，用户可停止/接管
└─ 接入运行：Mac 后台 / Windows 前台；Mac 锁屏续作、录制生成技能
```

Mac 和 Windows 都有 CU，但 Windows 当前明确占用活动桌面，不能在同一会话中后台操作并让用户照常使用。Mac 可在其他应用后台执行；官方也提醒不要同时让两项 CU 任务操作同一个应用。[平台场景说明][OPENAI-USECASE]

有两项值得直接借鉴。**Record & Replay** 让用户演示一次，系统观察动作和窗口内容后生成 skill，再按后续任务的新输入执行；它不是固定坐标宏。**Locked Use** 允许启用后的 Mac 在锁屏后继续可信 CU 任务，依赖专门授权插件、短时解锁和遮屏保护，本机键鼠介入会重新锁定。[录制与复用][OPENAI-RECORD]、[Locked Use][OPENAI-CU]

浏览器扩展可以使用现有标签页与登录态；内置浏览器有独立会话。云端浏览器与本机桌面是不同执行环境，不能拿云端运行能力证明本机 Linux CU。Appshots 只是分享当前界面上下文，也不等于已经授权 Agent 控制该应用。[浏览器扩展][OPENAI-EXT]、[Browser][OPENAI-BROWSER]、[Appshots][OPENAI-APPSHOTS]

### WorkBuddy：原生电脑操控与浏览器操控是两个入口

```text
WorkBuddy Computer Use
├─ 找应用窗口：客户端安装/启用电脑操控；窗口对象接口未公开
├─ 看界面：屏幕截图识别；浏览器另有 DOM、标题和 URL
├─ 点击输入：原生点击、键盘输入；浏览器点击/填写/滚动
├─ 拖动调整：原生界面拖动；跨调用持按合同未公开
├─ 看执行过程：可接管、终止；后台小窗描述见发布转引
└─ 接入运行：默认关闭、单独授权；企业可禁用或限定使用成员
```

官网链接的 PC 隐私指引 **§3.6.4** 正式定义了截图、点击、键盘和拖动，并说明默认关闭、单独授权、可随时接管/终止。企业文档也把“电脑操控”和“浏览器操控”分别管理。这足以确认它有原生桌面 CU，不能再概括为“只会操作网页”。[PC 指引][WB-PRIVACY]、[企业控制][WB-ADMIN]

浏览器帮助公开了 DOM、截图、受控标签和登录态等具体能力；这些属于网页路线，不能移植成所有桌面应用的合同。11 月的 CU 公测、Mac/Windows、后台及画中画说明来自官方公告的媒体转引，本次原公众号要求验证，故不据此承诺各平台所有操作都不抢键鼠。国产 Linux 客户端可安装，也不证明其原生 CU 已覆盖 Linux。[浏览器说明][WB-BROWSER]、[发布转引][WB-NEWS]

### DSH：原生 provider 已有完整的应用、窗口与无障碍接口

```text
DSH 原生 Computer Use（Mac / Windows）
├─ 找应用窗口：发现/选择/启动应用，列窗口并取得窗口对象
├─ 看界面：AX / UIA 无障碍树、窗口截图、变化摘要
├─ 点击输入：元素动作、文本/按键、指针移动/悬停、显式系统输入
├─ 拖动调整：整段拖动与独立 down / move / up，持按跨调用保留
├─ 看执行过程：截图与调用记录、持按提醒和清理反馈（Windows 路线有差异）
└─ 接入运行：应用授权/撤销；停止与失连清理；可向其他宿主提供 MCP
```

不能把 DSH 仅当“外接我们 SDK 的壳”。当前官方原生 provider 已有 AX/UIA、窗口对象、分步按键/鼠标，以及持有状态和清理机制。正常程序/轮次结束可以保留持按；不同输入路线的取消、重置和失连清理覆盖并不完全一样，见下文。它还提供独立 CU MCP 给其他宿主。[provider 分类][DSH-OVERVIEW]、[共享 CU 合同][DSH-API]、[独立 MCP][DSH-MCP]

**后台能力需分平台和动作。** Windows 默认窗口消息路线可不改变前台，显式系统输入另有批准与前台要求；滚动有自己的系统指针限制，不能概括为全部后台。Mac 分步按下要求目标应用已经在前台，否则拒绝，还会检查真实指针是否落在目标窗口；它不会替调用者自动激活。这不同于我们 `App.begin_drag` 的原窗口定向路线。[Windows 输入规则][DSH-WIN]、[Mac 分步输入源码][DSH-MAC-WORKER]

**源码核对还发现 Windows 默认后台消息的清理范围需要收窄。** 该版本 `getHeldInputs/releaseHeldInputs` 查询的是系统输入记录，后台窗口消息的持键/按钮另存，并在连接关闭时另行释放。因此不能仅凭共享说明，就宣称后台路线也完整覆盖跨调用提醒和 reset 清理。这是静态源码发现，尚未实测为具体桌面故障。[原生分派][DSH-WIN-DISPATCH]、[后台记录][DSH-WIN-INPUT]

持按期限是另一个维度：该版本指导允许持续至显式松开，配置中的单次操作超时、点击保持时长也不等于跨调用的总期限；核对原生持有记录后，未见本项目式绝对到期字段与调度机制。因此下文比较的是“有没有持按总期限”，不是“有没有任何清理”。[持按指导][DSH-HELD]、[配置][DSH-CONFIG]、[Mac 持有记录][DSH-MAC-HELD]、[Win 持有记录][DSH-WIN-HELD]

### Kimi：Work 已有桌面 CU，Windows 插件还公开了具体操作合同

```text
Kimi Computer Use
├─ 找应用窗口：Work 可列当前应用；Win 插件可列应用/窗口并启动应用
├─ 看界面：读取应用内容与截图；Win 插件公开 UIA 树和窗口截图
├─ 点击输入：点击/滚动/输入/快捷键；Win 插件还有 UIA 控件操作
├─ 拖动调整：支持拖拽；Win 插件公开一次性直线/路径拖动
├─ 看执行过程：Win 插件有输入租约、Escape 打断与 JS cell 结束清理
└─ 接入运行：主动安装 CU；Mac 通常后台，Windows 可能占用真实键鼠
```

普通对话或普通 Agent 任务不自动获得本机控制权；Work 可以主动安装 Kimi Computer Use。官方 Code 插件说明进一步区分平台：Mac 多数操作后台执行，少量弹窗可能前置；Windows 不能可靠地全程后台输入，可能激活窗口并使用真实键鼠。不能把泛化宣传的“后台”当成 Windows 无条件保证。[Work 能力说明][KIMI-WORK]、[平台说明][KIMI-PLUGINS]

本次还读取了官方链接的 Windows 插件 **0.3.13** 文档：有 HWND 窗口选择、UIA 索引、截图、真实键鼠、路径拖动及 Escape。截图与 UIA 不保证同一原子时刻；一次路径拖动执行后会结束，公开 API 未提供跨调用 `begin/move/observe/release`。此结论仅适用于该插件公开合同，不扩大为 Kimi Mac 或所有 Work 版本都没有。[官方英文下载入口][KIMI-DOWNLOAD]、[官方 Windows 插件包][KIMI-ZIP]

Kimi 另有基于浏览器调试协议 CDP 的浏览器扩展，能够复用登录态、读取结构化页面并操作表单。桌面 CU 与浏览器控制应分别统计。[浏览器扩展原理][KIMI-BROWSER]

### 豆包：桌面控制之外，已把“演示操作生成技能”做成独立能力

```text
豆包工作的 Computer Use
├─ 找应用窗口：本地电脑任务可调用本机应用；稳定窗口接口未公开
├─ 看界面：观察网页与电脑界面；AX / OCR 等底层合同未公开
├─ 点击输入：在授权范围操作部分电脑界面；细分动作合同未完整公开
├─ 拖动调整：跨观察持按、状态与期限合同未公开
├─ 看执行过程：企业说明要求主桌面持续显示控制状态，并允许键鼠介入停止
└─ 接入运行：本地 / 云端分开；手机续接电脑任务；录制桌面操作生成技能
```

当前官方帮助确认本地电脑操作和云端运行两种位置。企业安全白皮书要求主桌面控制有授权提示、持续可见状态，并允许用户键鼠介入停止；不据此保证每种个人版采用相同策略。历史 Windows 独立虚拟桌面、不抢本机键鼠等细节来自发布转引；不能因此断言当前 Mac、Windows 主桌面和云端采用同一机制。[工作任务模式][DOUBAO-MODE]、[安全白皮书 §6.3][DOUBAO-SECURITY]、[虚拟桌面发布转引][DOUBAO-NEWS]

官方现有独立教程“录制电脑操作并生成技能”，明确覆盖浏览器和桌面软件，支持边操作边讲解，结束后生成、修改和试运行技能。这是我们当前经验库之外的一种学习入口。手机遥控电脑只是把任务交给已连接电脑；豆包手机助手操作手机则属于另一设备范围，不算桌面三后端支持率。[录制技能][DOUBAO-RECORD]、[工作任务模式][DOUBAO-MODE]、[手机助手][DOUBAO-PHONE]

## 三款产品与我们的主要 CU 能力对照

表格按较大的用户能力组织，接口名只用于区分看起来相似、实际上不同的行为。Kimi 具体执行细节指上述 Windows 插件；DSH 指固定提交的原生 provider。来源与限制在相应行保留。

| 大能力 / 用户问题 | 本仓库 | ChatGPT | Kimi | DSH 原生 |
| --- | --- | --- | --- | --- |
| **本机平台：在哪台电脑上做？** | Mac / Windows / Linux；完整 Linux 图像与模拟输入主要限 X11。 | 官方本机 CU 为 Mac / Windows。 | 官方 CU 为 Mac / Windows；不由客户端平台推导 Linux CU。 | 原生 provider 为 Mac / Windows，未交付原生 Linux provider。[DSH provider][DSH-OVERVIEW] |
| **选择目标：操作哪个应用、哪个窗口？** | App / Element 绑定；窗口选择接口三端有差异。 | 用户指定获准应用/流程；底层窗口对象合同未公开。 | Work 可列应用；Win 插件有应用、HWND 窗口与启动入口。[Win 插件合同][KIMI-ZIP] | App / Window 对象、应用发现/启动、窗口目录。[DSH 接口][DSH-API] |
| **读懂界面：图像还是控件？** | AX / UIA / AT-SPI 树与截图。 | 能看获准界面；Appshots 有图像及可用文本，未公开同等控件 API。[Appshots][OPENAI-APPSHOTS] | Win 插件有 UIA 树和窗口截图，不保证同一瞬间。[Win 插件合同][KIMI-ZIP] | AX / UIA 树和独立窗口截图，也有树变化摘要。[DSH 接口][DSH-API] |
| **从图中文字定位：有 OCR 区域吗？** | Mac / Win 内置 OCR，可产生当前图像的 VisualRef；Linux 无内置 OCR。 | 未公开独立 OCR 区域接口；不能判定内部没有 OCR。 | 本次 Win 插件文档未公开独立 OCR 区域接口。 | 固定版本未提供原生 OCR 区域/VisualRef；仍可让视觉模型理解截图。[DSH 协议][DSH-SCHEMA] |
| **常规输入：能点、填、滚吗？** | 支持，原生语义与指针/键盘路线依平台和控件而异。 | 支持获准应用的常规操作，存在应用类别限制。[Computer Use][OPENAI-CU] | 支持；Win 部分输入占用真实键鼠。[Kimi 平台说明][KIMI-PLUGINS] | 支持；语义操作、定向消息与系统输入分开。[DSH 接口][DSH-API] |
| **悬停与持续按键：先移过去不点，或按住键再操作？** | 无独立自由 hover/move、通用 key-down/up 公共 API；组合快捷键已支持。 | 产品未公开完整动作合同。 | 本次公开 Win 合同不足以确认同等分步按键接口。 | 公开 mouseMove、sendKeyEvent down/up；Mac 默认悬停与系统移动语义不同。[DSH 接口][DSH-API] |
| **普通拖动：从这里拖到那里？** | 三端支持，Linux 限 X11。 | 产品未完整公开拖动参数及路径合同。 | 支持；Win 有单次直线/路径拖动。[Win 插件合同][KIMI-ZIP] | 支持指定同一窗口起点/终点的一次性拖动；时长/步数为 provider 配置，不是公开路径序列。[DSH 接口][DSH-API] |
| **边拖边看：保持按住，读新图后再决定？** | begin_drag → move_and_observe → 再移动/释放，三端均有。 | 产品同等接口未公开，不判为没有。 | Win 0.3.13 公开的是一次性路径拖动，未提供跨调用持按接口。[Win 插件合同][KIMI-ZIP] | 分步 down/move/up 与截图可组合；输入跨程序/轮次保留。提醒存在，但 Win 后台消息未进入同一持有记录。[DSH 接口][DSH-API]、[Windows 分派源码][DSH-WIN-DISPATCH] |
| **松手保障：停止或失联怎么办？** | 主动释放、取消/失连清理、从按下起算的 1–60 秒绝对期限。 | 产品手势级合同未公开。 | Win 有输入租约、Escape 和 cell 结束清理；不等于跨调用手势总期限。[Win 插件合同][KIMI-ZIP] | 有多类清理；Win 后台路线另有断连清理，reset 覆盖不能一概而论。该版本未实现持按总期限。[DSH 接口][DSH-API]、[Windows 分派源码][DSH-WIN-DISPATCH] |
| **人机并用：会抢我的电脑吗？** | App 定向路线和全局路线区分；Win/Linux 普通输入仍可能占用前台，不能一概承诺无干扰。 | Mac 可后台；Windows 同会话前台接管。[平台说明][OPENAI-USECASE] | Mac 通常后台；Win 可能前置并使用真实键鼠。[Kimi 平台说明][KIMI-PLUGINS] | Windows 可定向消息；Mac 分步按下要求目标已前台且真实指针命中窗口。不要把一种动作扩大到全部操作。[Windows 规则][DSH-WIN]、[Mac 输入源码][DSH-MAC-WORKER] |
| **人能控制范围和停止吗？** | 全局输入许可、取消、Windows Esc；参考 Agent 可选检测用户活动后暂停。没有成套逐应用批准/撤销面板。 | 逐应用批准/撤销、管理员策略、停止/接管。[管理配置][OPENAI-ADMIN] | Mac 系统授权/本地 Agent 开关；Win Escape 和输入租约。[Kimi 平台说明][KIMI-PLUGINS]、[Win 插件合同][KIMI-ZIP] | 应用批准/拒绝/撤销、系统输入开关、停止和清理反馈。[DSH 接口][DSH-API] |
| **离开电脑后：锁屏还能继续吗？** | 运行要求是已登录且未锁屏；无内置解锁生命周期。 | Mac 可选 Locked Use；Windows 仍需解锁。[Computer Use][OPENAI-CU] | Win 合同要求已解锁交互桌面；Mac 同等锁屏续作合同未公开。[Win 插件合同][KIMI-ZIP] | Win 检查桌面锁状态；未提供 ChatGPT 式授权解锁流程。[Windows 规则][DSH-WIN] |
| **教一遍再做：能录制人类操作吗？** | 有已验证 App 方法经验库；没有录制人类演示并生成技能的入口。 | Mac Record & Replay。[Record & Replay][OPENAI-RECORD] | 本次 CU 材料未核实同等功能，不把一般 Skills 当成录制。 | 本次原生 CU 子系统未提供同等录制入口。 |
| **网页有专用控制路线吗？** | 浏览器可作为桌面 App 操作；无自带浏览器扩展/DOM/tab 专用接口。 | 有浏览器扩展、现有标签页及独立浏览器环境。[浏览器扩展][OPENAI-EXT] | 有独立浏览器扩展和结构化页面读取。[Kimi 浏览器][KIMI-BROWSER] | 本次原生 provider 的 browser capability 为 false；其他插件另算。[DSH 协议][DSH-SCHEMA] |
| **能嵌到别的 Agent 里吗？** | 公开 Python SDK / MCP / 参考 Agent。 | 产品 CU 入口与开发者 Computer Use API 分开；不能当作同一 SDK。 | Code CU 以官方插件提供；Win 有持久 JS cell 和公开使用合同。[Win 插件合同][KIMI-ZIP] | 有对象 API、原生 provider 和独立 CU MCP。[DSH MCP][DSH-MCP] |

本仓库各行依据：[公开类型](../../computer_use_engine/__init__.pyi)、[三端特性树](../backend-feature-tree.md)、[接口矩阵](../backend-api-matrix.md)、[App 定向拖动](../app-drag.md)、[运行前提](../../README_CN.md)、[用户活动暂停](../../computer_use_agent/activity.py)。这不是给产品打一个总分：平台覆盖、用户体验与接口可维护性是不同结论。

## 我们有、指定对照对象当前没有提供的能力

以下只列能落到版本、接口或官方限制的差异；不把“公开文档少”当成“能力少”。

| 我们多提供什么 | 对谁成立、证据是什么 | 用容易理解的例子说明 |
| --- | --- | --- |
| **Linux X11 原生桌面执行** | Claude Desktop Linux beta 明确尚无 CU；DSH 固定版本只有原生 Mac/Win provider。ChatGPT、Kimi 当前公布的本机 CU 平台也只列 Mac/Win，但不据此否认第三方/云端扩展。[Linux 限制][CLAUDE-LINUX]、[DSH provider][DSH-OVERVIEW] | 在 Linux 本机打开一个有图形界面的业务软件，读取 AT-SPI 控件并点击、输入、拖动。Wayland 仍不能等同 X11。 |
| **内置 OCR 区域与可操作的 VisualRef** | 相对 DSH 固定版本原生 schema/实现成立；其 AX/UIA 和截图都有，但未提供 OCR 区域数据合同。相对闭源产品内部实现不下“没有”的结论。[DSH 协议][DSH-SCHEMA] | 应用的“导出”文字画在图片上、无障碍树没有按钮时，用 OCR 找到文字区域并引用。我们的此能力仅 Mac/Win。 |
| **跨调用持按并获得下一次观察** | 相对 Kimi Win 插件 0.3.13 的公开 API 成立：它提供一次性 drag/drag_path，没有同等跨调用持按入口；不外推所有 Kimi 产品。[Win 插件合同][KIMI-ZIP] | 拖动一个图形，模型先看“还差多少”，仍保持按住，再决定下一段怎么移。事先给一整条路径不是同一种能力。 |
| **持按总期限与明确剩余状态** | DSH 已有持有记录/释放确认，不能说它不清理；差异是该版本没有与我们的绝对期限相同的机制，正常 turn 结束仍可保持按住。[DSH 接口][DSH-API] | Agent 按下后迟迟没有下一步，即使没有主动发“松开”，我们的手势到期仍进入释放；期限不是每次移动后重新计时。 |
| **Mac 原窗口定向的分段持按路线** | DSH Mac 分步 toggleMouse down 要求目标已经在前台且真实指针命中窗口，否则拒绝；我们的 App 手势固定原窗口，不依赖把真实指针移过去。[Mac 输入源码][DSH-MAC-WORKER]、[定向拖动](../app-drag.md) | 在另一个应用继续工作时，让 Agent 向指定窗口发分段拖动；具体控件是否接受这种输入仍需验收，不能保证所有软件有效。 |

此外，我们公开的三端统一接口、动作影响/部分失败回执、图像引用失效规则，便于集成方维护和排障。这是**公开合同的价值**；对 Claude、ChatGPT 等未公开相同细节的产品，不能直接改写成“它们没有状态、没有无障碍树、没有可靠清理”。

## 对方有、我们当前交付还缺少的 CU 能力

| 缺口 | 谁已经提供 | 对我们意味着什么 |
| --- | --- | --- |
| **自由悬停、分步按住/松开键** | DSH 有自由移动/悬停和独立按键 down/up；Anthropic API 另有 mouse_move 与定时 hold_key，后者不等于跨调用保持按键，也不代表 Code 产品默认接口。[DSH 接口][DSH-API]、[API 动作][CLAUDE-API] | 例如鼠标移到图标上等待提示；或用 DSH 的分步按键在按住期间继续观察。现有 click、组合键与拖动手势不能完整替代；适合补到输入接口。 |
| **逐应用授权、拒绝与撤销管理** | ChatGPT、Claude、DSH 各有产品内应用访问控制。[管理配置][OPENAI-ADMIN]、[Claude 应用权限][CLAUDE-DESKTOP]、[DSH 接口][DSH-API] | 用户能明确“只允许操作这几个应用”。我们的全局输入开关、OS 权限和 Mac 窗口取像许可，尚不构成整套应用操作授权体验；可由宿主与 SDK 配合。 |
| **录制人类 GUI 演示并生成技能** | ChatGPT Record & Replay（Mac）；豆包工作有桌面/浏览器录制教程。[Record & Replay][OPENAI-RECORD]、[豆包录制教程][DOUBAO-RECORD] | 用户亲手做一遍，后续换输入复用。我们已有经验库，但没有这个示教入口。`auto_record_gui` 只记录路由耗时/成败/成本，不是录制人类动作。[采样实现](../../computer_use_agent/toolkit.py) |
| **专用浏览器控制** | ChatGPT、Kimi、WorkBuddy 的浏览器控制/扩展。[浏览器扩展][OPENAI-EXT]、[Kimi 浏览器][KIMI-BROWSER]、[WorkBuddy 浏览器][WB-BROWSER] | 使用现有登录态、选定标签页、读取结构化页面。我们能用桌面路线操作浏览器，但没有这套专门能力，应该作为可选 provider 评估。 |
| **Mac 锁屏后的受控续作** | ChatGPT Locked Use。[Computer Use][OPENAI-CU] | 用户离开、电脑锁屏后继续任务。我们要求解锁图形会话；这是权限与运行生命周期工程，不能简单取消“锁屏检查”来实现。 |
| **面向用户的远程发起/续接桌面任务** | Claude 的已连接电脑任务、ChatGPT Remote、豆包手机续接电脑。[Claude CU 帮助][CLAUDE-HELP]、[平台说明][OPENAI-USECASE]、[豆包任务模式][DOUBAO-MODE] | 从手机给自己的已在线电脑派任务、查看进度。我们可被远程宿主集成，但本仓库没有独立交付对应连接、授权和接续 UI。 |

**已有能力不要误删。** 我们已具备取消/清理、Windows Esc 停止、原生预览，以及参考 Agent 可选的 `pause_on_user_input`。后者在派发边界检测用户活动，不等于即时中断所有在途输入。应补齐“用户怎样接管、接管后怎样恢复”的完整体验，而不是说当前完全不能人工干预。[活动暂停](../../computer_use_agent/activity.py)、[展示与运行能力](../backend-feature-tree.md)

## 厂商怎样介绍 CU，哪些表达值得参考

这里仅分析 CU 的发布和介绍，不拿整个 Agent 产品发布中的办公、代码、内容创作充数。

| 产品 / 材料 | 它先讲什么 | 我们可以怎样借鉴 |
| --- | --- | --- |
| Claude，2026-03-23 CU 专门发布 | 从打开应用、看屏幕、点击输入讲起，说明没有专门工具时如何操作现有软件，再介绍逐应用批准和停止。[CU 发布][CLAUDE-LAUNCH] | 先给“在没有 API 的软件中完成一次界面任务”的例子，再说用的是无障碍树还是图像。 |
| Codex，2026-04-16 更新中的 CU 部分 | 强调自己的光标、后台执行、用户可继续使用其他应用，举 GUI 测试场景。[CU 发布段落][OPENAI-LAUNCH] | 把“会不会抢我的鼠标和窗口”放在介绍前部；随后写平台条件。 |
| WorkBuddy，当前正式入口与发布转引 | 电脑/浏览器操控分开；原生授权、可接管，后台小窗作为可感知卖点。[管理入口][WB-ADMIN]、[发布转引][WB-NEWS] | 不只给支持清单，还展示在哪启用、正在控制什么、如何停止。转引不升级成技术保证。 |
| DSH，当前官方 CU 文档 | 先说明由哪个 provider 实现，再公开 App/Window/无障碍/输入与授权边界。[CU 文档][DSH-OVERVIEW] | 对集成者说明“共享接口”和“平台真正执行”的边界，保留版本与源码证据。 |
| Kimi，当前 CU 插件说明 | 用“操作桌面软件”和无接口软件举例，然后解释安装与 Mac/Win 差异。[插件介绍][KIMI-PLUGINS] | 大特性用自然语言，技术条目紧跟具体平台限制；不把“后台”写成无条件承诺。 |
| 豆包，当前录制教程与执行说明 | 把“在哪里运行”“能否介入”“教一次以后复用”作为可发现的入口。[录制教程][DOUBAO-RECORD]、[任务模式][DOUBAO-MODE] | 将任务复用讲成用户动作，而不只写“支持经验库”。 |

据此，本项目对外可这样介绍：**让 Agent 找到指定应用和窗口，通过无障碍树、截图与 OCR 了解界面，完成点击、输入和拖动；复杂拖动可以保持按住、看图后再调整。用户能查看执行过程，并按平台条件控制操作范围与停止执行。** 后面接三端矩阵，明确哪些路线需要前台、哪些只限 X11。

## 对特性树维护的建议

项目维护树已按 2026-12-11 反馈调整为[八大类、25 项二级能力及对应接口](../backend-feature-tree.md)，补齐决策、模型交互、编译与复用。该维护树已更新到 develop@8b0f140；本研究的竞品与我方比较仍保留文首注明的调研基线，不将后续实现自动补算为当时结论。研究结论仍按下面的大能力维护，不拆成几十种鼠标动作。建议在后续设计中评估以下增量，**尚未实现的不能先打勾**：

| 建议顺序 | 要解决的用户问题 | 放在哪一类维护 |
| --- | --- | --- |
| 先补执行接口缺口 | 鼠标仅悬停、按住键后继续观察/操作；同样定义范围、停止与清理。 | 输入操作（INPUT）；具体方法进入接口清单。 |
| 先补使用控制体验 | 我允许它操作哪些应用，怎样接管，何时恢复。 | 接入运行（RUN）与执行过程（SHOW）；区分宿主 UI 和后端强制边界。 |
| 评估流程学习入口 | 我演示一次，能不能生成可检查、可修改的流程。 | 接入运行（RUN），与已有经验库衔接；不是重新命名 GUI 采样。 |
| 分层评估扩展 | 专用浏览器 provider、远程桌面任务、锁屏续作。 | 独立运行模式/provider；不混进三端基础点击“支持”一栏。 |

这份顺序是基于公开能力差异的建议，不是成功率测试或已确认排期。Linux OCR、Wayland 等原有平台缺口仍按后端清单维护。

组会可以用三句话介绍：**第一，六款产品都已进入真正的 GUI 操作范围，不能再只比较聊天或办公成品。第二，我们的差异要落在 Linux、OCR 引用、持按反馈及期限等明确合同上，不能泛称后台和拖动独有。第三，要补的是更完整的 CU 使用体验：授权接管、演示复用、专用浏览器与特定运行模式。**

## 证据与后续更新

- 外部事实核对到 2026-12-10；更新时重新确认产品入口、版本和平台，而不只替换日期。历史发布叙事不能覆盖当前限制。
- DSH 链接固定到源码 SHA。Kimi Windows 公开 ZIP 本次 manifest 为 `0.3.13`，SHA-256 为 `d3bc92f4c9fe6b3321eace98121c7dc2756067ff66ae7a423d8f6ffc2f56565a`；`latest` 地址会变，下次应重新核对，不能把本文当成未来版本合同。
- 本次只读文档/源码。没有运行 Kimi 插件、DSH 原生 provider 或 Claude API 参考执行器；没有读取竞品本机配置。公开实现证据与真实业务验收分开。
- WorkBuddy 公众号原文未直接取得，后台/画中画等相应内容保留转引标记；豆包官方帮助 Markdown 已直接读取。没有把“未公开”转换为“不支持”。
- 如需比较真实效果，再用同一自然任务、相同应用与窗口条件，观察最终界面、工具回执和保存结果；不得用模型口头“完成”代替验证。

[CLAUDE-CLI]: https://code.claude.com/docs/en/computer-use
[CLAUDE-DESKTOP]: https://code.claude.com/docs/en/desktop#let-claude-use-your-computer
[CLAUDE-LINUX]: https://code.claude.com/docs/en/desktop-linux#whats-not-in-the-linux-beta-yet
[CLAUDE-HELP]: https://support.claude.com/en/articles/14128542-let-claude-use-your-computer-in-cowork
[CLAUDE-API]: https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool#available-actions
[CLAUDE-DEMO]: https://github.com/anthropics/claude-quickstarts/blob/main/computer-use-demo/computer_use_demo/tools/computer.py
[CLAUDE-LAUNCH]: https://claude.com/resources/articles/dispatch-and-computer-use
[OPENAI-CU]: https://learn.chatgpt.com/docs/computer-use
[OPENAI-USECASE]: https://learn.chatgpt.com/use-cases/use-your-computer-with-codex
[OPENAI-RECORD]: https://learn.chatgpt.com/docs/extend/record-and-replay
[OPENAI-EXT]: https://learn.chatgpt.com/docs/chrome-extension
[OPENAI-BROWSER]: https://learn.chatgpt.com/docs/browser
[OPENAI-APPSHOTS]: https://learn.chatgpt.com/docs/appshots
[OPENAI-ADMIN]: https://learn.chatgpt.com/docs/enterprise/managed-configuration
[OPENAI-LAUNCH]: https://openai.com/index/codex-for-almost-everything/
[WB-PRIVACY]: https://privacy.qq.com/document/preview/771d9a58551449e9a7e7445ebfe04966
[WB-ADMIN]: https://cloud.tencent.com/document/product/1831/140758
[WB-BROWSER]: https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Right-Sidebar
[WB-NEWS]: https://www.ithome.com/1/030/222.htm
[DSH-OVERVIEW]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/docs/subsystems/computer-use.md
[DSH-API]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua/README.md
[DSH-SCHEMA]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua/src/protocol.ts
[DSH-WIN]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-windows/README.md
[DSH-MAC-WORKER]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-macos/native/Sources/CuaNative/AXWorker.swift
[DSH-WIN-DISPATCH]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-windows/native/entry/DesktopExecutor.cs
[DSH-WIN-INPUT]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-windows/native/entry/Input.cs
[DSH-MCP]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-mcp/README.md
[DSH-HELD]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua/src/guidance.ts#L79-L93
[DSH-CONFIG]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua/src/config.ts#L53-L69
[DSH-MAC-HELD]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-macos/native/Sources/CuaNative/HeldInputs.swift#L5-L24
[DSH-WIN-HELD]: https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/packages/experimental/cua-windows/native/entry/HeldInputs.cs#L7-L115
[KIMI-WORK]: https://www.kimi.com/help/others/capability
[KIMI-PLUGINS]: https://www.kimi.com/code/docs/kimi-code-cli/customization/plugins.html
[KIMI-DOWNLOAD]: https://www.kimi.com/code/docs/en/kimi-code-cli/customization/plugins.html
[KIMI-ZIP]: https://cdn.kimi.com/kimi-computer-use-windows/latest/kimi-cu-win-plugin.zip
[KIMI-BROWSER]: https://www.kimi.com/help/kimi-browser-extension/kimi-browser-extension-how-it-works
[DOUBAO-MODE]: https://www.doubao.com/work/docs/zh-cn/articles/047323472965-work-task-mode.md
[DOUBAO-SECURITY]: https://www.doubao.com/work/docs/zh-cn/articles/774225564205-security-white-paper.md
[DOUBAO-RECORD]: https://www.doubao.com/work/docs/zh-cn/articles/888659392109-record-to-skill.md
[DOUBAO-NEWS]: https://g.pconline.com.cn/x/2180/21805335.html
[DOUBAO-PHONE]: https://o.doubao.com/

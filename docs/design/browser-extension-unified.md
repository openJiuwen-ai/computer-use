# 让同一个助手从日常 Chrome 查到结果，再交到桌面应用

## 1. 背景与问题

用户说“帮我打开 Booking 搜索冰岛今晚的酒店，把搜索栏的第一个酒店链接存到备忘录”。交付物是备忘录中可核对的首家酒店链接。搜索框里写着冰岛、日历勾选了两天、网页返回了首家酒店、链接已保存，这四件事各有不同的证据。

旧试点把网页范围授权同时当作工具清单，执行者拿不到桌面工具。后加的保存链接步骤只覆盖了一个应用。另一个问题出在浏览器入口。即使用户已同意委托，Chrome 没开放调试连接，SDK 仍然无法接入日常资料。改开干净的浏览器又会丢失登录态。

## 2. 目标与非目标

一次委托里，执行者能在获准的网站及桌面应用之间来回操作。SDK 负责连接、观察、证据、活动检测和停止。WorkSwarm、DSH 等宿主负责让用户核准任务、指定是否必须使用已有资料、展示结果。普通桌面任务可以省略网站。

扩展支持 macOS、Windows 和 Linux 的 Chrome、Edge 本机消息注册。一个连接同时承载一个站点任务。不会将网站许可兑换为整个桌面的访问权，不处理登录凭据、验证码或支付。跨注册域、新开的独立结果标签、其他浏览器和组织集中分发需要单独适配。

## 3. 业界调研

[OpenAI 浏览器扩展说明](https://learn.chatgpt.com/docs/chrome-extension)将安装和网站访问分开，提供单次、记住该站和全部网站选项。本方案沿用这三种选择，授权单位为界面列明的注册域及子域，只接受 HTTPS。授权保存在该浏览器资料内。站点被拒绝或撤销后先停，工具栏可清空记录。

[Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)连接扩展与本机进程。[chrome.debugger](https://developer.chrome.com/docs/extensions/reference/api/debugger)只支持部分 CDP 域，Chrome 也会显示调试提示。扩展改变了接入、标签绑定、权限和断开处理。已有 AX 语义、DOM 节点校验、动作回执可复用。[Edge 本机消息](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/native-messaging)使用独立注册入口，和 Chrome 共用 SDK 的站点授权与执行协议。

## 4. 方案设计

### 谁调用谁

WorkSwarm 试点中，主模型沿用 `task_tool`，完整委托一次。下方是调用示意，网站首页由宿主核验。下面的 browser_home 是试点宿主参数，其他产品可以使用自己的委托接口。执行模型看到 `browser_action` 和 `computer_use`，无需再次委托桌面助手。

```json
{
  "subagent_type": "cua_agent",
  "task_description": "在 Booking 搜索冰岛今晚的酒店，把第一家酒店的链接存到备忘录并核对。",
  "browser_home": "https://www.booking.com/"
}
```

其他产品可以直接用 SDK 装配同一执行者。以下假设宿主已有模型和用户批准的任务。

```python
from computer_use.browser import BrowserAccess
from computer_use_agent import AgentConfig, create_agent

access = BrowserAccess.for_site("https://www.booking.com/", require_existing=False)
agent = create_agent(
    model,
    config=AgentConfig(
        browser=True, browser_backend="cdp", browser_with_desktop=True,
        browser_timeout_ms=75000, allow_global_input=False, pause_on_user_input=True,
        require_site_start=True, resume_on_page_idle=True,
    ),
    access=access,
)
```

由宿主按正常会话方式调用、结束时关闭 Agent。要求已有账号时传 `require_existing=True`。此时接不进扩展或获准的 CDP 连接就返回原因，禁止无登录态重试。普通公开查询只有在开始时未接通扩展才可用隔离 Chrome。扩展拒绝后不换路线。原有只读授权拒绝混入桌面工具。

执行模型用同一个网页工具完成导航、读回和操作。以填写目的地为例，e16 和 snapshotId 都要从当次快照取得。控件编号在同一份文档中可保持稳定，快照标识仍需更新。

```json
{"kind":"navigate","url":"https://www.booking.com/"}
```
```json
{"kind":"snapshot"}
```
```json
{"kind":"type","target":{"by":"ref","snapshotId":"<当前快照标识>","ref":"e16"},"text":"冰岛"}
```

### 架构、流程与目录

```mermaid
flowchart TD
    H["WorkSwarm / DSH 交代整个目标"] --> A["一个 cua_agent · 一份进度"]
    A --> B["browser_action · 网页"]
    A --> D["computer_use · 桌面"]
    B --> S["SDK 浏览器会话 · 校验站点和页面"]
    S --> C["Chrome / Edge 扩展 · 使用日常资料"]
    S --> I["获准的直连或独立浏览器"]
    D --> O["CUA Driver · 应用、窗口、原生输入"]
    C --> R["核对回执和实际状态"]
    I --> R
    O --> R
    R --> A
```

```mermaid
flowchart TD
    A["委托完整的查酒店和保存任务"] --> B{"网站已获准？"}
    B -- 未决定 --> C["在扩展内选择本次、本站、全部或拒绝"]
    C -- 允许 --> D["核对标签、文档、表单"]
    B -- 已允许 --> D
    C -- 拒绝 --> X["停止并交还进度"]
    D --> E["填写地点，读回候选和日期"]
    E --> F{"已看到目标日期的结果列表？"}
    F -- 否 --> G["检查页面变化或列表入口"]
    G -- 证据不足 --> X
    G -- 有新证据 --> D
    F -- 是 --> H["提取首家链接，调用桌面工具"]
    H --> I["回读新备忘录，核对名称和链接"]
    D -- 用户干预任务页 --> P[暂停本任务的网页和桌面操作]
    P -- 连续空闲 5 秒 --> Q{仍是获准的原页面？}
    Q -- 是，重新观察 --> D
    Q -- 否 --> X
    P -- 主动停止、断连或超时 --> X
```

```text
computer-use/
├── computer_use_agent/
│   ├── toolkit.py、connection.py        同时提供网页和桌面工具
│   ├── browser_state.py、rails.py       把网页证据送给下一轮模型
│   └── activity.py、browser_handoff.py  判断活动与暂停范围
├── browser_adapter/
│   ├── access.py、site.py              建立站点会话并核验范围
│   ├── extension/                       安装、本机通信、权限和标签绑定
│   ├── refs.py、controls.py             快照、控件编号、字段验证
│   └── backends/cdp/                    CDP 输入、读回和接管检测
├── computer_use_engine/browser/         BrowserWorker、动作预算与回执
├── interface_adapter/mcp/browser.py     网页工具声明和结果投影
└── os_adapter/                          原生桌面后端
```

### 登录态和接管

[按浏览器安装本机桥](browser-access.md)后，由浏览器启动连接。宿主同意整项 CUA 委托，扩展确认当前网站。若两边都没有记住决定，首次会看到两个不同的提示。转到备忘录时没有第三次桌面审批。日常资料只选“本次”时，下次任务仍会询问该站。“所有网站”也不会让一个任务随意跳转到其他注册域。

授权时可以单独勾选“本次在前台显示任务标签”，默认为关闭，不随网站许可保存。同窗口下有活动的精确首页，或只有一个匹配的首页，就绑定它并保留草稿。其余情况在同一资料中新建后台标签，沿用登录状态。网页授权只包含指定站点内的首页导航、观察、任务标签、点选和输入。网页跨站、标签关闭、用户停止、超时会使连接失效。SDK 不读取用户 Cookie，扩展也不要求用户打开远程调试端口。

### 从“输入过”到“能证明”

1. AX 树告诉模型每个控件的角色、名称和状态。普通字段的值由同一文档内对应的 DOM 节点补读。每次观察最多核对 32 个字段，每个值最多展示 512 字符，标注截断。密码、一次性验证码、支付字段等按控件标记保护。普通文本也可能含个人信息，网站授权页应明确告知会发送给模型。
2. 同一文档内控件编号与浏览器节点及角色绑定。展开人数菜单会插入滑块，搜索按钮仍保留原编号。操作还需携带当前快照标识，防止沿用刷新前的页面。输入框已有完全相同的文字时返回匹配成功，跳过再次输入。
3. SDK 将输入匹配、候选点击、日期勾选和提交证据送给下一轮。点击候选只证明派发，日期勾选只证明表单状态。仍需根据结果页和目标应用回读判定完成。任务进度仅保留结构化事实，不把网页正文作为下一轮指令。
4. 站点 CDP 监听任务页内受信任的输入，区分 SDK 自身事件。用户接管后即使模型改用桌面也要暂停，开启 resume_on_page_idle 后，SDK 约每 0.5 秒检查一次，以最近一次外部输入为准，连续空闲 5 秒后复核授权、标签、文档和输入序号。恢复后的第一次工具请求必须重新获取快照。等待最多 60 秒，用户主动停止、失权或页面身份无法确认时交回。已发出且结果不明的写入禁止重放。桌面只读且能确认不会激活窗口的操作可继续。可能抢焦点的桌面写入仍检查全局活动。无法确定当前键鼠接收者时，不能保证所有后台写入都无干扰。
5. 后台标签有时已经收到关闭点击，淡出动画还停在第一帧。SDK 仅在确认同一对话框开始有限的退出动画、且输入已释放时，短暂模拟该页焦点以推进绘制，最长观察两秒，最后恢复。不会再点一次或切到前台。普通网页弹层在原网页内处理，避免把桌面点击误判为外部输入。

### 桌面活动和网页活动怎样区分

| AgentConfig | 默认 | 试点 |
| --- | --- | --- |
| `allow_global_input` | 开 | 关，禁止显式全局鼠标键盘输入 |
| `pause_on_user_input` | 关 | 开，桌面活动影响可能占用前台的操作 |
| `resume_on_page_idle` | 关 | 开，获准的任务页空闲后自动复核 |
| `require_site_start` | 关 | 开，网页任务先绑定目标，再开放桌面工具 |

在计算器输入不会触发任务页接管。桌面操作仍按原规则检查整机空闲，能证明安全的后台观察可继续。其他桌面操作在派发前发现空闲不足 3 秒时等待，达到 5 秒后要求模型重新观察。若等待期间又触碰任务网页，网页的接管检查同样生效。受限后台点击策略单独评审，不是这里的依赖。

## 5. 初步实验结果

在 Mac Chrome 的 WorkSwarm 本地试点中，主模型和执行模型均为 deepseek-flash。试点把委托候选限定为 cua_agent，验证同一执行者完成网页和桌面操作。外部活动由 macOS 自动化模拟。

- 从已登录的京东搜索礼物，核对详情页和新备忘录中的商品链接。另一次滚动后约 5.09 秒自动恢复。这两项来自不同轮次。
- 在 Booking 查询冰岛当晚的住宿。前台操作计算器时后台导航与读取继续。滚动任务页后，SDK 自最后一次输入记录起约 5.06 秒自动恢复。首次动作是新快照，随后保留原日期继续查找，结果首项和新笔记链接一致。

一次干预恰逢点击发出且文档切换，系统拦住了结果不明的重试。另有一次初始连接中断。以上是移植前的试点记录。其他系统和 Edge 仍需浏览器实机验收。

## 6. 风险与回滚

扩展有调试标签页的能力，需信任本机宿主及同一系统账户下的进程。注册域范围覆盖子域。网页可通过自身脚本产生业务副作用，无法单靠授权消除风险。账户切换、外发和支付等仍遵守宿主确认规则。

如需中止，点击 Jiuwen CUA 图标停止本次控制，也可以撤销全部站点授权。移除本地扩展后，在安装时的 Python 环境执行 `python -m computer_use_browser.extension.install --remove` 注销本机桥。停用试点不影响其他 WorkSwarm 实例。

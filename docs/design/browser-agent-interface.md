# 主 Agent 和执行模型各调用什么

[整体方案与三层调用示例](browser-unified-execution.md) · [CDP 和 AX 边界](browser-cdp-scope.md)

## 主 Agent 发出一次委托

JiuwenSwarm 主模型沿用 `task_tool`。试点参数如下，`task_description` 中保留原值、目标、限制和停止条件。工具同步等待被委托的执行者交付，模型不用为每个控件重新派任务。

```json
{
  "name": "task_tool",
  "arguments": {
    "subagent_type": "cua_agent",
    "task_description": "在指定的礼盒商品页填写 For Lin，选深蓝色，核对寄语和颜色，不提交。分不清就交回候选。"
  }
}
```

| 参数 | 用法 |
|---|---|
| `subagent_type` | 必填字符串。试点的浏览器任务选 `cua_agent` |
| `task_description` | 必填字符串。一整件事的描述，传入用户指定的链接、原值和核验条件 |
| `resume_task_id` | 首次省略。仅有可恢复的原任务才传，试点只允许复核，不重复写入 |

不增加 `app.delegate` 或 `inputs` 等参数。旧 `browser_agent` 专用的 `browser_capabilities` 在试点工具说明及参数中移除。框架本身仍由 JiuwenSwarm 使用。

## 主 Agent 实际能收到什么

普通试验由脚本模型输出下面的文字，真实页面记录验证了内容。工具内部另有 `agent_id` 等字段，主模型收到的内容经过筛选。

```text
已在原页面读回寄语和深蓝色，点击次数为 1。

{"browser_orchestration":{"retryable":false}}
```

超时试验在子代理读回后、委托交付前触发真实超时清理。工具层的 `success=true` 表示收到工具结果，任务仍可能超时。主 Agent 收到暂停说明与以下元数据，编号已替换。

```json
{"browser_orchestration":{"resume_task_id":"R","status":"timeout","retryable":true,"page_state":"retained"}}
```

主 Agent 可以用下列调用复核。`R` 必须来自刚才同一主会话的结果。

```json
{"name":"task_tool","arguments":{"subagent_type":"cua_agent","resume_task_id":"R","task_description":"仅核对原页面的寄语和颜色，报告已完成的步骤。"}}
```

原页核对成功后返回 `page_state=verified` 和 `retryable=false`。页面变更、已过期或重放返回 `blocked`、`unverified`。这次恢复不会输入任何文字，也不会打开新标签。复核结束即释放连接。任务过期不会自动重新执行。

| 标识 | 交给谁 | 绑定什么 |
|---|---|---|
| `resume_task_id` | 主 Agent | 任务的恢复资格，还需核验原页 |
| `targetId`、`documentId` | 执行者 | 目标标签和文档 |
| `snapshotId`、`ref` | 执行者 | 这一张结构快照中的控件 |
| `actionId`、`continuation` | 执行者 | 一次动作与补定位机会。续接不给新时限 |

## 三种接入方式

- **JiuwenSwarm**。在宿主创建 `JiuWenSwarmDeepAdapter(sdk_browser_pilot=True, sdk_browser_backend="cdp")`。试点默认关闭，开启后默认使用 Playwright。当前是构造参数，无产品界面开关。宿主仍需安装本轮 SDK 与所选依赖。
- **自有主模型**。`python -m computer_use_mcp --browser-headless --browser-backend cdp`，或调用 `BrowserSession(backend="cdp", headless=True)`。这两种入口可以独立于 agent-core 执行。接入方保留自己的模型循环。
- **参考 Agent**。它使用 openJiuwen 的通用 Agent 框架。已有 `model` 时可按以下形式调用。

```python
from openjiuwen.core.single_agent import create_agent_session
from computer_use_agent import AgentConfig, create_agent

async def run_browser_task(model, instruction):
    async with create_agent(model, config=AgentConfig(browser=True, browser_backend="cdp")) as worker:
        return await worker.invoke(
            {"query": instruction},
            session=create_agent_session(card=worker.card),
        )
```

[参考 Agent](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/computer_use_agent/agent.py#L80-L113) 返回其框架结果，不提供 JiuwenSwarm 的 `browser_orchestration` 格式。上例执行完就退出上下文，适用于一次完整任务。要支持暂停和恢复，宿主需持有同一工作进程和浏览器连接。自带任务循环的主模型也可以直接充当执行者，按下表逐步调 MCP 或 Python，无需安装 JiuwenSwarm。

## 1. 执行者使用的入口

| 调用方 | 入口 | 负责什么 |
|---|---|---|
| 执行任务的模型 | 一个工具 `browser_action`，直接传动作对象 | 选择目标、看回执、必要时看图补点、读回业务结果 |
| 产品或参考 Agent | `AgentConfig(browser=True)`，或启动 `python -m computer_use_mcp --browser` | 显式启用，持续复用同一 MCP 连接，将文字和图片传回模型。默认桌面模式没有此工具 |
| 自己写调度的宿主 | `from computer_use.browser import BrowserSession`，再调 `session.perform(action, timeout_ms=15000, cancel=event)` | 持有会话、动作时限和取消信号，另管任务总预算、权限、用户交接和业务防重 |
| SDK 内部 | 引擎调浏览器适配器或 OS 适配器 | 复核页面，决定执行方式，跟踪有无派发。`BrowserDriver` 是内部接口 |

浏览器模式只注册浏览器工具。原生输入由引擎按条件调用，模型拿不到任意桌面脚本执行入口。默认有窗，可加 `--browser-headless` 关闭窗口输入，`--browser-timeout-ms` 设置每个动作的总时限。默认 15 秒，模型看图的等待时间也计入。连接自有 Chrome 的 `endpoint` 和 `target_id` 由受信 Python 宿主指定。默认选择 Playwright。直连模式使用 `cdp` 可选依赖，浏览器驱动不需要 Playwright。

这描述的是 SDK 浏览器模式。[agent-core 既有 Browser Agent](https://gitcode.com/openJiuwen/agent-core/blob/eabf255300b85bea892d28bf706010a1dfbea90c/openjiuwen/harness/tools/browser_move/playwright_runtime/browser_capabilities.py) 按能力清单装配 `browser_click`、`browser_snapshot`、`browser_fill_form` 等多个工具。JiuwenSwarm 试点才让执行子代理使用上述单工具。主代理负责委托和验收。宿主无需照搬 JiuwenSwarm。

## 2. 一个工具，哪些动作

下面是一次 MCP `tools/call` 的参数部分。模型填写 `arguments` 里的字段，无需再套一层 `action`。示例中的 T、D、K 只代指实际回执里的值。

```json
{
  "name": "browser_action",
  "arguments": {
    "kind": "type",
    "targetId": "T", "documentId": "D",
    "target": {"by": "role", "role": "textbox", "name": "寄语"},
    "text": "给小林"
  }
}
```

| kind | 调用时给什么 | 结果或约束 |
|---|---|---|
| `navigate` | `url`，HTTP 或 HTTPS | 在当前标签打开目标。不能靠再次导航恢复草稿 |
| `tabs` | 无 | 列出当前浏览器上下文中的标签，取得标签标识 |
| `switch` | `targetId` | 指定要绑定的标签。绑定后重新观察 |
| `newPage` | 可给 `url` | 新建并选中标签 |
| `closePage` | 当前页，可附 `targetId` | 仅关闭本会话创建且仍有可返回来源页的标签 |
| `snapshot` | 默认读结构，`mode:"vision"` 请求原生窗口图 | 结构快照读顶层 `targetId` 与 `value.documentId/snapshotId/text/truncated`。窗口图需要有窗和原生能力 |
| `inspectImage` | `target` 使用本轮 `iN` 图片编号和 `snapshotId` | 只读可见 HTML 图片，可能滚动。返回 `coordinateSpace=image_only`、`imageSize` 和 `clipped`，不带点击凭据 |
| `locate` | 结构化 `target` | 唯一匹配后描述控件，含 `value.text/value/bounds`，敏感值受限 |
| `waitFor` | 结构化 `target` | 等目标可见再读取。普通点击计数为零时不保证等待未来出现的控件 |
| `click` | `target` | 点一个目标。遇重名、禁用、遮挡先停下 |
| `type` | 结构化 `target` 和 `text` | 替换字段内容。受保护的输入要求用户处理 |
| `drag` | 起点 `target` 和终点 `to` | Playwright 结构化拖动给两个定位条件，直连后端暂未开放。原生视觉拖动的终点给图内坐标 |
| `continue` | `continuation`、整数 `x,y`，拖动另给 `to:{x,y}` | 在返回图片内补点，沿用原动作编号、期限和取消信号 |
| `discard` *原型新增* | `continuation` | 放弃尚未写入的补定位请求。原型等待补点期间拦截新动作 |

**目标写法**　下表是 `target` 的值。默认优先语义目标，只有宿主或页面证据明确时才使用 CSS。模型不应凭空猜测选择器。

| 如何定位 | 最小示例 | 适用范围 |
|---|---|---|
| 当前编号 | `{"by":"ref","snapshotId":"S","ref":"e7"}` | 仅限本次快照的 locate、waitFor、click、type。失效后先重读。引用 waitFor 只核对当前节点，不重查同名节点 |
| 角色和可访问名称 | `{"by":"role","role":"button","name":"保存草稿"}` | 名称精确匹配。两处“选择”会得到 `target_not_unique` |
| 文本 | `{"by":"text","query":"保存草稿"}` | 精确文字 |
| CSS | `{"by":"selector","query":"#result"}` | 指定网页元素 |
| 明确请求的窗口图 | `{"by":"vision","screenshotRef":"S","x":90,"y":60}` | 先做视觉快照，再新建点击或拖动。这个流程有两个动作编号 |
| 具名区域里的选项 *原型新增* | `{"by":"intent","within":"礼盒颜色画布","query":"深蓝色"}` | 仅 `click`。先在区域内找同名按钮，符合要求的主文档 Canvas 才能返回局部图 |

顶层 `actionId` 可省略，由 SDK 生成。对从结构快照决定的控件操作，建议同时传 `targetId` 与 `documentId`，避免切错标签或刷新后沿用旧依据。前者标识标签，后者来自文档加载标识，同文档重绘仍可替换元素。`mode:"dom"` 限制结构化执行。`mode:"vision"` 用于显式视觉路径。原型新增 `type.sensitive=true` 时按 `grant_required` 拦截，不能把明文秘密先发给模型。

**实际校验边界**　工具顶层 JSON Schema 只强制 `kind`，并拒绝额外字段。具体动作还需执行层校验。例如 `{"kind":"click"}` 能通过静态 Schema，却缺少可执行目标。上表给的是调用时应满足的条件。建议下一版把各动作条件同时写进工具定义与运行时校验。

### 直连数量框和看图

根据当前快照中 `[e21] spinbutton Qty.` 和 `[i1] image main product photo`，下面三行各给出一次 `browser_action` 的参数。若中途读取了新快照，需要换用新编号。

```json
{"kind":"type","text":"2","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S","ref":"e21"}}
{"kind":"inspectImage","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S","ref":"i1"}}
{"kind":"locate","targetId":"T","documentId":"D","target":{"by":"role","role":"spinbutton","name":"Qty."}}
```

数量用 `text` 传入正整数字符串，范围 1–9999，仍要满足页面限制。不要设置 `entry="keys"`。写后 `value.verifiedQuantity` 表示即时读回。最终余额或数量的独立核验要重新读取站点，案例中的 `locate` 给出 `value.value`。遇到 `quantity_mismatch` 时执行结果未知，不能补写。图片部分可见时只回答看得清的内容。`image_obscured` 表示当前遮挡，`unsupported_image` 表示不支持这种图片，二者均不授予点击权限。

### 长列表如何续读

第一段 `{"kind":"snapshot"}` 返回 `truncated=true` 且有 `nextCursor` 时，可以只继续读下一段。下例中 session 为上文创建的 BrowserSession。

```python
first = session.perform({"kind": "snapshot"})["value"]
if first.get("nextCursor"):
    page = session.perform({
        "kind": "snapshot", "cursor": first["nextCursor"],
        "targetId": first["targetId"], "documentId": first["documentId"],
    })
    if page["status"] == "ok":
        print(page["value"]["snapshotId"], page["value"]["text"])
```

前一段的 e1 与新一段的 e1 可能指向两件不同的商品。每次只用最新段的 snapshotId 和编号。旧游标或列表重排会返回 stale_cursor。文档变化时重新核实目标。分页不负责加载下一网页。浏览器 MCP 会跟踪相同的观察，第三次证据仍无变化时可返回 blocked / no_progress，宿主应交回已核实事实和缺口。直接调用 BrowserSession.perform 的宿主要自行管理观察循环。

## 3. 读懂回执，再决定下一步

MCP 的 `structuredContent` 是结构化回执，第一段文本内容也是同一份 JSON，有图时另附 PNG。Python SDK 直接返回字典，有图时使用 `imageBase64`。这两个入口的图像交付方式不同。

| 看哪个字段 | 如何使用 |
|---|---|
| `status`、`reason` | `ok` 可继续核验，`needs_grounding` 要补看图片。这两类 MCP 的 `isError=false`。遇到 `blocked/error/timeout/cancelled/unknown` 查明原因再决定 |
| `attempts[]` | 看 `route`、`phase`（若有）和 `dispatch`。读取也可能是 `notDispatched`。只有确定没写、原因符合且现场可验证时才评估其他机制 |
| `actionId`、`remainingMs` | 对照两次回执是否为同一动作，余量不能因补定位而重置。早期拦截等回执可能省略余量 |
| `targetId`、`value` | 识别标签、读取本次结果。结构快照把文档号放在 `value.documentId`，并非所有回执都有此字段 |
| `continuation`、`screenshotRef` | 前者用于补全原动作，后者引用图像。二者用途分开，不保存或重放令牌 |

**一个原型实测的例子**　以下每行都是一次 `arguments`，省略了外层 MCP 信封。首行执行后才有 T、D，第二行返回 `needs_grounding` 和图片才可发送第三行。坐标只适用于当次图。

```jsonl
{"kind":"snapshot"}
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"intent","within":"礼盒颜色画布","query":"深蓝色"}}
{"kind":"continue","targetId":"T","documentId":"D","continuation":"K","x":135,"y":10}
{"kind":"locate","targetId":"T","documentId":"D","target":{"by":"selector","query":"#result"}}
```

测试回执依次出现 `dom / no_dom / notDispatched`、`web / observe / notDispatched`、`web / input / dispatched`。第二、三行同一动作，余量由 7749 降至 7508 毫秒。图上坐标从左上角算起，`region_css` 是网页裁剪图，`window_image` 是原生窗口图。原型明确标出坐标系，PR 的补图只可能是原生窗口。

**版本差异影响调用方式。** PR 只有普通 `click/drag` 在 `no_dom` 且尚未派发、有窗且窗口证据通过等条件下才可申请原生补图。无头时没有原生兜底。原型里直接查一个名叫“深蓝色”的按钮仍可能得到 `no_dom`，需要模型给出具名区域或当前快照的 `canvas-…` 区域引用才有网页局部图。缺少区域依据时不要自行切换到全屏盲点。

看到 `dispatched`、`partial` 或 `unknown`，先读回实际结果或交给用户，禁止换工具重发。复用 `actionId` 的会话内防重无法代替跨进程、跨订单的持久业务防重。用户接手与恢复在原型中是 Python 宿主的 `pause()/resume()`，模型工具未开放。

新开发版允许以当前 `[within=canvas-…]` 引用代替区域名称。`type` 的可选 `entry="keys"` 适合空普通输入框的短文本逐键输入。`snapshot` 中的 `[last-canvas-input]` 只提示最近点过的画布。见[取色、实时换算和富文本的范围](browser-live-coverage.md)。

## 4. 核对源码

本地开发版共 14 种动作，新增 `inspectImage` 并区分 `eN` 控件引用和 `iN` 图片引用，保留 `by:"intent"` 和 `discard`。配置后端是宿主的决定，不能在工具参数里覆盖。下方历史链接指 PR #105 的 12 种动作版本，不含上述扩展。

[工具定义与回执](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/interface_adapter/mcp/browser.py) · [参考 Agent 注册](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/computer_use_agent/toolkit.py) · [会话和预算](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/computer_use_engine/browser/session.py) · [快照投影](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/browser_adapter/page.py) · [目标与操作](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/browser_adapter/actions.py)

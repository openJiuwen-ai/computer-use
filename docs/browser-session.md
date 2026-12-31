# 浏览器会话（实验功能）

支持独立浏览器任务和桌面任务中的网页步骤。参考入口为 [BrowserSession](../computer_use_engine/browser/session.py)，选路发生在 SDK 内。普通 Agent 的内置桌面 MCP 默认启用 `--with-browser`，同时提供桌面工具和 `browser_action`。设置 `browser_auto=false` 可关闭该扩展。自定义 MCP 保持原工具集。全桌面 [AsyncAgent](../computer_use_agent/async_agent/README.md) 在进程内复用同一 BrowserWorker 实现。两种混合入口由模型选择网页动作，首次使用时启动临时 CDP 会话，不自动接管个人标签页。先在隔离测试环境使用，暂不用于交易或共享个人浏览器。

新增具名图片只读裁图 `inspectImage` 和数量框替换。详见[从委托到驱动的示例](design/browser-unified-execution.md)和[字段说明](design/browser-agent-interface.md)。

## 前后台共同维护入口

前台 AsyncAgent 和后台 ComputerUseAgent 各自保留对话及浏览器会话。两边共用网页动作协议、校验、执行与观察实现。关闭全局输入的混合模式使用无头 Chrome，不提供原生窗口操作。

| 改动范围 | 维护位置 |
| --- | --- |
| 前台命令解析、桌面交接 | [WebSession](../computer_use_agent/async_agent/web.py)、[Device](../computer_use_agent/async_agent/device.py) |
| 后台工具声明、MCP 接入 | [Toolkit](../computer_use_agent/toolkit.py)、[Server](../interface_adapter/mcp/server.py) |
| 两端共用的动作校验、串行执行和回执 | [BrowserWorker](../computer_use_engine/browser/worker.py)、[BrowserSession](../computer_use_engine/browser/session.py) |
| 页面观察、引用和变更监听 | [BoundPage](../browser_adapter/page.py)、[AXRefs](../browser_adapter/refs.py)、[changes](../browser_adapter/changes.py)、[records](../browser_adapter/records.py) |

两端的网页动作都通过 SDK。前台直接调用内部的 `computer_use.browser.worker.BrowserWorker`，后台经 [MCP 协议转换](../interface_adapter/mcp/browser.py) 调用同一个类。动作参数和能力范围由 [schema.py](../computer_use_engine/browser/schema.py) 定义，重复观察由 [progress.py](../computer_use_engine/browser/progress.py) 判断。Worker 返回 SDK 字典，MCP 再封装为工具结果。两个入口各自持有会话、编号和取消状态。

SDK 的同步公开入口仍是 `BrowserSession.perform()`。它提交 `BrowserAction` 到 `SessionPipeline`，由 [BrowserPipeline](../computer_use_engine/interaction/browser.py) 调用 `BrowserSession.execute()`。SDK 管理操作预算、派发状态、视觉回退和快照交付。独立的 `browser_adapter` 包实现浏览器驱动，CDP 和 Playwright 共用 [ChromiumDriver](../browser_adapter/backends/base.py) 的目标和文档校验、快照参数映射、编号操作、标签页分发及会话清理。驱动分别实现连接、切换和输入等底层操作。

网页采集和动作优化放在共用层，两个入口只处理各自的命令、交接和展示。普通快照优先走 [DOM 采集](../browser_adapter/dom_view.py)，记录查询直接走 DOM。改动后可运行 `python -m pytest tests/unit_tests/agent/test_mixed_browser.py computer_use_agent/async_agent/tests/test_web.py` 验证两个入口，再运行 `python tests/manual/async_browser.py` 统计真实 Chrome 的 AX 调用。

## 在当前源码上运行

使用 Python 3.11 以上环境、已安装的 Google Chrome。原生窗口输入另需本版原生驱动。按[源码构建说明](build-from-source.md)准备本机环境。源码安装时加上可选依赖，例如 `python -m pip install -e ".[browser,mcp]"`。参考 Agent 再加 `agent`。桌面操作无需安装 Playwright。直连 Chrome 选择 `python -m pip install -e ".[cdp,mcp]"`，无需安装 Playwright 和 Agent 框架。结构化和网页内像素路径都不会拉起原生驱动。

```python
from computer_use.browser import BrowserSession

# 直连 Chrome 使用 [cdp]。使用 [browser] 时可以省略 backend，默认选择 Playwright。
with BrowserSession(headless=True, backend="cdp") as session:
    page = session.perform({"kind": "navigate", "url": "https://docs.python.org/zh-cn/3/"}, timeout_ms=30000)
    if page["status"] == "ok":
        tree = session.perform({"kind": "snapshot", "targetId": page["targetId"]})
        # A successful tree has text and documentId in tree["value"].
```

- 默认有窗，首次动作启动临时独立 Chrome。退出上下文释放本实例的进程和临时目录。指定 `headless=True` 或 `native=False` 禁用原生输入。
- 受信宿主也可指定本机的 `endpoint` 与明确的 `target_id`。使用前由宿主核验实例、授权及资料目录归属，只借用该任务独占的浏览器上下文。关闭 SDK 会话只断开连接。禁止把端点或凭据交给模型。连接丢失不会按网址重建原页。
- 一个会话一次处理一个动作。传入 `timeout_ms` 作为动作总上限和 `cancel=threading.Event()` 作为宿主取消通道。宿主限制任务总预算，向每步传入两者中更短的时间。SDK 默认动作上限 15 秒。有模型识图的场景需按实际延迟配置。
- MCP 使用 `python -m computer_use_mcp --browser --browser-timeout-ms 120000`，无需桌面时可加 `--browser-headless`。仅注册 `browser_action`，动作对象直接作为参数，图像为单独 PNG 内容块。参考客户端可用 `AgentConfig(browser=True, browser_timeout_ms=120000)`。方式在创建会话时固定。不要在动作间重新启动 MCP 进程。

## 三种执行方式

[BrowserDriver](../browser_adapter/browser_driver.py) 规定引擎使用的内部接口。[BrowserAdapter](../browser_adapter/session.py) 或 [DirectDriver](../browser_adapter/backends/cdp/driver.py) 管理一个 Chrome 连接和选中的页面。默认后端的普通定位与表单采用 Playwright，身份、可访问性和网页坐标输入使用这条连接提供的 CDP 会话。直连后端通过 WebSocket 连接 Chrome，不加载 Playwright。

- 普通输入框和按钮走结构化操作。按钮唯一、可见且可操作时直接执行。
- 要在具名区域里选一项，用 `{"kind":"click","target":{"by":"intent","within":"礼盒颜色画布","query":"深蓝色"}}`。先找该区域内名称相符的按钮，查不到才核对这个区域自身是否为可操作的画布。无头或禁用原生输入时也支持。不会拿区域外的同名按钮、另一个画布或整个窗口代替它。不要把画布本身当作按钮点中心。
- 原有无区域约束的结构化点击、拖动请求在目标缺失且满足原生条件时可获得原窗口图。显式 `by=vision` 仍使用窗口截图。两种图像的坐标不能交换。

## 选择网页后端和引用

受信宿主可用 `BrowserSession(backend="cdp")`、MCP 的 `--browser-backend cdp` 或 `AgentConfig(browser=True, browser_backend="cdp")` 选择直连。默认 `playwright`。两种后端都能按分组和状态读 AX、按当前编号点击和填写、看网页局部图。直连使用主文档控件及开放 Shadow DOM，暂不承诺跨帧、复杂编辑器或结构化拖动。需要复杂表单时创建 Playwright 会话，禁止通过更换后端补发未确认的操作。

假设当前快照返回 `value.snapshotId=S`，`value.text` 中礼盒乙组下面有 `[e8] button 选择`。使用本次快照的真实标识构造动作。

```json
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S","ref":"e8"}}
```

新结构快照替换原编号表。禁止把旧编号与新快照拼接。编号只接受 locate、waitFor、click、type。节点更换、语义不一致、页面或帧身份变化会拒绝旧引用。编号不能作为视觉输入的依据。需要回读时先核实派发状态，再重新观察。

### 按需比较网页快照

第一次调用 `{"kind":"snapshot"}`，保存完整的 `value.text` 和 `value.snapshotId`。
仅在仍持有上一次完整视图时，才在下一次结构快照中传入 `afterSnapshotId`，值为上一次的
`snapshotId`。不要与 `cursor` 或视觉模式混用。未指定时仍返回常规快照。

- 返回 `delivery=unchanged` 时复用上一份文本。
- 返回 `delivery=patch` 时，按首行以下的 `行号: 新行内容` 替换原文对应行（从 1 开始，只去掉行号、冒号及紧随的一个空格）。
- 这两种模式都要核对 `baseSnapshotId`，保存重建后的完整视图，后续动作一律使用**新** `snapshotId`。
  基线丢失时重新请求不带 `afterSnapshotId` 的快照。没有 `delivery` 时按常规快照处理，包括分页检查。

自有 HTTP(S) 页面默认优先读取 DOM。首次快照在隔离环境中建立当前文档的节点映射并启动 MutationObserver。普通文本、嵌套按钮、图片链接、常用 ARIA 角色和标签、表格及原生下拉框可直接生成快照。具名图片使用独立的 i 编号。表单值与可编辑区内容不进入快照。编号仍绑定在当前标签页和文档，执行时按原节点重新核验名称、状态和目标，不按文本重找同名节点。

复读时先处理未交付的变更。纯文本变动可更新对应行，结构和属性改变则在页面内重建视图。每次读取复核可见性及勾选等实时状态。基线一致且行数相同时，隔离环境只返回改动行。页面内部仍有样式和状态检查，不能把零行变化当作业务完成。调用方无需传入增量参数即可使用这条采集路径。

默认路径允许在 DOM 结果中补充少量叶控件。名称或角色无法可靠解析时，使用该节点的后端标识调用 `Accessibility.getPartialAXTree`，关闭关联节点展开。只接收目标节点的角色、名称和允许的状态字段。每次快照最多补读 8 个节点，补读后复核事件版本和文档身份。叶控件在再次观察或执行时重新核验。页面未变化时可复用首次投影，同时更新快照编号和分页凭证。

兜底条件包括局部证据不足、超出补读预算、画布、子框架、开放的 Shadow DOM、结构超限和隔离环境不可用。这些情况沿用原有 AX 快照路径。借用的标签页不会自动安装监听。普通快照会在需要时重新启动监听，显式的 `domWatch=stop` 会使该监听生成的 DOM 引用失效。运行 `python tests/manual/dom_first.py` 可在两种后端复验增量行数、失效引用和 AX 回退。

以下规则控制返回给调用方的文本。静态文本和已编号控件可以按行替换，行数或控件映射发生变化时交付完整视图。仅在同一文档、控件映射稳定且两次视图完整时尝试缩短交付。
网页与桌面共用交付开关、过期时间和变化规模限制。分页、画布与身份不确定的情况保留常规交付。

在已经回退到 AX 的页面上，复用 AX 基线并局部刷新需要开启 `COMPUTER_USE_TREE_INCREMENTAL=1` 并保持 Tree Cache 开启。桌面和网页共用缓存容量管理、过期、写入代次、强制刷新及探测预算，按来源分开淘汰。网页以标签页绑定为边界，缓存只保留生成快照需要的 AX 字段，不保留表单值。浏览器观察的有效期为 30 秒，期限内收到可定位事件会从事件起延长 30 秒，最迟在首次采集后 150 秒失效。桌面窗口的有效期不变。监听不可用、已过期、全局变更或验证失败时，旧内容不能直接复用。

AX 回退路径首次采集按完整 AX 节点数分流。少于 512 个节点时直接全量读取，超过 8192 个节点时不保留基线。中间范围内允许缓存完整的内部语义树，即使输出已分页。分页仍需核验前缀，不能使用交付补丁。

MutationObserver 汇总文本、子列表、显隐和控件状态变化，合并包含关系和附近的小型兄弟分支。单批最多验证 8 个区域，任一区域失败都丢弃整批。局部 AX 验证祖先路径，补读缺少的子节点，重新生成编号。隐藏分支需从父节点确认移除。在有效期内没有待处理变更时，核对焦点、视口、页面可见性、勾选及选中状态等证据，复用已采集的树并重新生成引用。静态复用不会延长监听期限。缺少明确的稳定信号或局部变化证据、根节点变化、复杂模态框、树不完整或超出预算时重新读取全树。局部读取不替代写操作前的目标校验。CSS、Shadow DOM 或脚本静默修改其他属性可能无法被观察到，默认关闭。

直连 CDP 的普通 `waitFor` 在首次查找失败后，会在隔离环境中短暂监听主文档变化。
事件只触发重新查找。属性赋值、布局和绘制变化可能不产生 DOM 事件，因此保留限时复查。
Playwright 的普通定位仍使用其原生等待，旧引用不会自动重绑。

### 持续观察 DOM 和回读任务控件

在自有标签页或通过 CDP 明确授权的现有标签页内，使用 `{"kind":"snapshot","domWatch":"start"}` 返回快照并启动当前主文档的持续观察。重复 start 返回当前累计值。监听在隔离环境内运行，记录属性、文本、子列表及输入事件计数，不保存事件历史和输入值。支持独立于 Tree Cache 使用。

- `{"kind":"snapshot","domWatch":"read"}` 仅读取累计变化批次 `revision`、分类计数和距离最近事件的 `quietMs`，不采集 AX 树。比较同一文档同一监听期间的结果。静默时间不能证明业务已完成。
- `{"kind":"snapshot","domWatch":"stop"}` 停止监听。切换绑定、文档离开或正常关闭会话也结束该监听。新文档需重新启动。
- `{"kind":"snapshot","afterSnapshotId":"<最近快照 ID>","focusRefs":["e1","e2"]}` 仅读取已知的 1 至 8 个控件。即使最近快照分页，也可使用已返回的编号。不支持与 cursor 或视觉模式混用。多个控件交叉复读，身份、状态或文档不确定时回退常规快照或拒绝过期引用。
- `scope=controls` 仅代表指定控件，不能据此推断页面其他内容。仅使用这次返回的编号及新 snapshotId。局部结果不进入全页补丁基线。较小的 AX 页面回退常规快照，`scope=full` 时仍需检查分页。

### 事件驱动的控件预采集（可选）

1. 首次读取 `{"kind":"snapshot","domWatch":"start"}`，选择需要反复验证的控件。
2. 发送 `{"kind":"snapshot","domWatch":"prefetch","focusRefs":["e1","e2"],"afterSnapshotId":"<当前 ID>"}`。该请求只启动监听，沿用原快照 ID。仅适用于非小型页面。借用标签页时，后台读取同样核验授权的目标、浏览器上下文、文档、主框架和来源。导航后必须重新授权，原控件编号失效。
3. 控件、后代和关联标签发生变化时，后台合并 45 ms 内的事件，预读所选控件。两次前台观察之间最多预读三批，只保留最新一批。使用同一组 focusRefs 和最近的 afterSnapshotId 回读。命中后仍实时复核所有控件，结果带 `prefetched=true`。单控件本来只读一次，预采集主要用于多控件交叉验证。
4. 控件版本、引用、文档、写入代次或当前状态不一致时不使用旧结果。预读证据最多保留五个窗口期限。读取新全页、切换关注范围或停止监听会取消旧任务。使用 `{"kind":"snapshot","domWatch":"stop"}` 停止。

预采集不会执行输入或替换前台引用。动态页面上后台请求可能增加总开销，按需开启。事件静默不代表网络请求或页面业务已完成。

### 多块画布与实时表单

网页快照可附带根元素 CSS 配色方案 `rootColorScheme`。`normal` 不能单独证明浅色背景。直连普通控件及编号填写已存在的相同非空值，可能返回 `value_already_set` 和 `notDispatched`。应核对输出，不能据此断言业务结果已经完成。

结构快照中的 `Canvas [within=canvas-…]` 可以没有名称。把当前 `within` 的值传入 `click` 的 `intent` 目标，`query` 描述区域内要选的选项。`needs_grounding` 会带局部图。按 `imageSize` 在局部坐标中选点，`continue` 点击只传本次续接凭证及整数 `x`、`y`，省略 `to`。新快照可能标出 `[last-canvas-input]`，表示同一文档中最近完成点选的画布。仅供对照附近输出，不能用作选择器、授权或成功证明。

遇到依赖键盘事件的实时计算器，可以从一开始就用短文本按键方式。普通空输入框支持 1 到 128 个可打印字符。下面的编号和快照标识用真实返回值替换。

```json
{"kind":"type","entry":"keys","target":{"by":"ref","snapshotId":"S","ref":"e2"},"text":"12850"}
```

对标有 `[editable]` 的可编辑宿主，直连路径支持用普通 `type` 整段替换并重新读取全文。确认上次输入结果前不要切换方式补写。[真实网站扩展范围](design/browser-live-coverage.md)。

## 动作与回执

| 动作 | 字段和行为 |
|---|---|
| navigate / newPage | url 使用 HTTP(S)。newPage 可省略地址。打开新页只能由新动作发起 |
| tabs / switch / closePage | switch 需要 targetId。closePage 只关闭本次显式打开且有可返回原页的标签 |
| snapshot | 默认返回结构化页面文本、页面标识和 documentId。原生窗口输入可用时 mode=vision 返回定向窗口截图 |
| locate / waitFor | 通过 target 获取文字、值、区域，或等待出现。区域使用网页坐标，不可直接用于原生操作 |
| type | target 和 text，使用表单填入语义。登录、验证码等交还用户。声明 sensitive 时返回 grant_required，暂未开放凭证写入 |
| click / drag | target，拖动另需 to。普通点击也支持本次快照的 ref。其他目标支持 role + name、text + query、selector + query 或已观察的视觉点 |
| continue | continuation 和 x、y，拖动另需 to 中的 x、y。坐标为 SDK 原图的像素，不能用缩略图、屏幕坐标或网页坐标代替 |

以原生路径的礼盒测试为例，先通过 `{"kind":"type","target":{"by":"selector","query":"#draft"},"text":"给小林"}` 填写。然后发送 `{"kind":"click","target":{"by":"role","role":"button","name":"深蓝色"}}`。缺少对应 DOM 目标且确认未派发，才会进入原生观察。已有目标禁用、不可见、歧义、取消、超时或可能已经派发时，均不自动补点。显式限定 `mode=dom` 可禁用本次备选。

1. `needs_grounding` 表示尚未点击。客户端查看 Python 回执的 `imageBase64` 或 MCP 图像块，确认目标符合原意且允许操作。没有有效点就停下。
2. 使用 `{"kind":"continue","continuation":"回执中的一次性令牌","x":整数,"y":整数}` 续接。沿用 actionId、原始截止时间和取消状态。模型等待计入同一预算。区域图待续期间，其他新操作返回 `grounding_pending`。目标改变或看不清时，可用 `{"kind":"discard","continuation":"原令牌"}` 明确放弃未派发动作并重新评估。过期或取消后不再占用会话。原生窗口图仍由新操作使其失效。旧令牌和重复动作编号不能重放。
3. 明确需要视觉定位时也可以先发 `{"kind":"snapshot","mode":"vision"}`，随后给 click 的 target 传 `by=vision`、`screenshotRef`、x、y。这是两项独立动作。不能拿需要续接的截图绕过原动作期限。
4. 下一步重新走结构化读取，例如 locate 读取 `#draft` 和 `#result`。有目标页约束时，传上一次观察的 targetId 和 documentId。刷新后旧文档依据失效。
5. `attempts` 保留每条路线的派发与清理事实。`dispatched` 说明输入已送出，业务效果仍要单独查验。发生部分输入、效果未知、写后观察缺失或清理异常时，保留已知结果，禁止盲目重试。清理不明时停用本会话的后续原生写入。

## 网页坐标的限制

`region_css` 图只含裁剪后的可见画布，1 图像像素对应 1 CSS 像素。局部原点由 SDK 持有。`window_image` 为原生窗口图。两者均以所返回图像的左上角为 (0,0)。续接仅提供整数坐标与令牌，禁止重选目标或改变机制。网页派发回执中的 `viewport_css` 表示换算后的视口点。检查 `attempts` 区分发送、清理和后续业务读回。清理按键可能在动作到期后短暂继续，期间不再发起新按下。

目前受支持的网页像素路径限于主文档、有唯一直接 aria-label 的常规矩形 Canvas 单击。首次观察可将其滚入视口。续接时复核同一目标、文档、布局、节点、区域图和接收元素。坐标过期、重绘、同位替换或遮挡会停止。动画可能导致误拒。移动端缩放、跨框架、任意自绘容器、网页坐标拖动及原生模态框尚未覆盖。后台派发可作用于不可见的已绑定原标签，只在获授权且独占的测试上下文使用。不得借此处理登录、交易或验证。

## 边界和复验

本版依赖 Mac 驱动的 nativeFocusedProcessCatalogue 与原窗口定向输入。由 CDP 核验标签、文档、布局与焦点，驱动按进程与实际焦点窗口过滤。使用 SDK 的窗口坐标映射，叠加视口局部图像比对，原生发送前再核对标签。当前只支持可验证的常规 Chrome 内容区布局。侧栏、非标准缩放、弹层和页面动画可能触发拒绝。不同进程间仍有检查与派发时差。多实例锁、用户授权、持久账本与业务防重需要宿主配合。模型输入的页面正文、URL 和图片可能包含敏感信息，只连接允许观察的环境。

在空闲、解锁的 Mac 桌面运行以下脚本，各选新的空输出目录。保持 Chrome 为前台。页面不提交订单。颜色识别由测试程序完成，只代表机制验证。

```sh
python tests/manual/browser_same_page.py --output /tmp/cua-browser-page
python tests/manual/browser_same_page.py --backend cdp --compare --output /tmp/cua-browser-three-routes
python tests/manual/browser_mcp.py --output /tmp/cua-browser-mcp
python -m pytest -o addopts='' tests/unit_tests/test_browser_session.py tests/unit_tests/test_browser_adapter.py tests/unit_tests/test_mcp_browser.py tests/unit_tests/agent/test_browser_agent.py tests/regression/test_browser_adapter_chrome.py tests/regression/test_browser_driver_chrome.py tests/unit_tests/test_browser_intent.py tests/unit_tests/test_browser_pixels.py
```

[礼盒页面](../tests/manual/browser_gift.html)也可单独用浏览器打开。Windows 本次未做原生验收，缺少焦点窗口能力时按不可用返回。禁止以不受约束的全局点击代替。

## 宿主让用户接手

只在受信宿主进程调用下面两个方法。不要注册为模型工具，或把票据写入对话和日志。宿主先停止投递，取消并等待在途动作清理完毕，确认暂停成功后再交给用户。

```python
seen = session.perform({"kind": "snapshot"})
if seen["status"] == "ok":
    hold = session.pause(target_id=seen["targetId"], document_id=seen["value"]["documentId"])
    if hold["status"] == "paused":
        # Wait for an authenticated host UI event from the owner, without observing the page.
        if owner_finished():
            fresh = session.resume(hold["ticket"])
            # Validate fresh["status"], then recheck business facts and permissions before scheduling.
```

暂停撤销尚未派发的视觉定位，拒绝本会话所有 perform 请求。忙时返回 session_busy，并未交接。默认五分钟有效，ttl_ms 由宿主控制。恢复只在原标签原文档执行一次结构化读取，不恢复任何点击或授权。错误票据、取消、超时、刷新或跳转均保持暂停。票据过期由宿主 close 清理。需要跨文档登录回跳时，当前版本结束该次自动续跑。不得重开同网址声称恢复成功。任务队列、用户身份、敏感信息过滤、业务授权和持久对账由宿主管理。此控制面限 Python SDK，未通过 MCP 暴露。

### 结构化记录观察

使用 `{"kind":"snapshot","domWatch":"records"}` 读取当前主文档中可见列表、表格行、文章和重复卡片的文本片段。返回的 `records` 包含 `id`、`kind`、`fields`，以 `order` 排序。记录 ID 仅在该观察期内标识 DOM 元素，不能作为操作引用，也不能作为商品等业务对象的永久 ID。

下一次携带上次的 `afterSnapshotId`。仅在 `patch=true` 时按 ID 更新记录、删除 `removed` 并采用新顺序，其他情况整体替换。监听沿用隔离环境中的 MutationObserver，合并 150 ms 内的变化。文本变化更新相应记录，结构或属性变化重新发现容器。停止监听或更换文档后重新建立基线。

此模式不读取表单值，不能与 cursor、focusRefs 或视觉模式合用。最多返回 300 条、每条 64 个片段及 1200 个文本字符，记录总序列化长度限制为 48000 个 UTF-16 代码单元。遇到截断、空结果、虚拟滚动、跨帧或只有图像的内容时需补读。结果不代表页面全部数据，也不证明价格、库存或操作成功。

### 浏览器内查询

已知列名时，可以在同一个 `recordQuery` 中直接使用表头。下面的查询筛选库存大于零的记录，返回价格最低的一行和匹配数量。

```json
{"kind":"snapshot","domWatch":"records","recordQuery":{"table":0,"filter":{"库存":{">":0}},"min":"单价","return":["名称","单价"],"count":true}}
```

商品卡片可用 `{"min":"price","return":["title","price"],"count":true}`。字段有 `title`、`price`、`text`、`status`、`number`。查询表格建议明确给出 `table`，尤其在有多张表或表头与卡片字段同名时。只有一张表且请求含非卡片字段时会自动选表。名称按当前表头匹配，忽略大小写和多余空白。缺失或重名会返回 `stats.error`，可改用列号。

`filter` 最多包含八个条件，条件之间取交集，支持 `=`、`!=`、`<`、`<=`、`>`、`>=` 和 `contains`。数值排名用 `min` 或 `max`，默认返回一条，可用正整数 `limit` 取前若干条。排名时 `stats.count` 为可排名条数，`stats.skipped` 为缺少可解析数值而排除的条数。只需数量时使用 `count:true` 并省略返回字段和排名。只覆盖当前已加载的记录，须检查截断、单位、缺失值和页面范围。不要与 `where/select/sort/aggregate` 混写。

给 `domWatch=records` 添加可选的 `recordQuery`。查询按页面当前主文档的表和列从 0 开始编号。示例先取表头，再筛选库存至少为 1 的记录，计算全部匹配项的数量与均值，返回第 2 列数值最高的三行。

```json
{"kind":"snapshot","domWatch":"records","recordQuery":{"table":0,"limit":0}}
```

```json
{
  "kind": "snapshot",
  "domWatch": "records",
  "recordQuery": {
    "table": 0,
    "where": [{"field": 1, "op": "gte", "value": 1}],
    "sort": {"field": 2, "direction": "desc"},
    "select": [0, 2],
    "limit": 3,
    "aggregate": {"field": 2, "op": "mean"}
  }
}
```

- 表格按单元格提取，保留空列；非表格的数值索引指向文本片段。可按 kind 限定 row、item 或 article。语义字段支持 title（标题或首个片段）、text、status、price（唯一带货币符号的金额候选）和 number（唯一独立数值片段）。无法识别的值返回 null。价格不代表最终可支付价格。
- where 中的条件同时生效，支持 eq、contains、lt、lte、gt、gte。数值支持英文千分位、小数点、Unicode 负号、尾部数字脚注和百分点。排序为数值排序，缺失值排在末尾。聚合可用 sum、mean、min、max，按筛选后、截取前的有效数值计算，使用 JS Number 精度。请检查 stats 中的 inspected、count、aggregate.valid 和 units。不同单位不能直接聚合。
- 同一查询允许使用 afterSnapshotId 增量读取。改变查询会刷新基线。每次返回最新统计，即使前三行没变。limit 仅控制返回行数。truncated、混合单位、跨行跨列、虚拟列表及未加载的分页需要进一步核验，不能用当前结果推断全站数据。

### 普通 Agent 自主选择

普通 Agent 在 `AgentConfig(browser=True)` 下默认开启 `browser_local_query`。模型根据用户意图和当前证据选择结构快照、视觉或本地查询，不额外调用分类模型。桌面模式不会因为看见某个浏览器进程而自动接管网页。若使用自定义 MCP 服务，应核对它支持相同的 browser_action 协议。设置 `browser_local_query=false` 会在该 Agent 的工具定义和提示词中去掉查询，普通快照和已有 records 观察仍可用。

表格目录请求为 `{"kind":"snapshot","domWatch":"records","recordQuery":{"limit":0}}`。它返回 `stats.tables` 中的表索引、可见行数（包括表头）、列名和样例。表索引按文档顺序分配，隐藏表格可能造成跳号。最多预览 12 张表、每张前 20 列、每个字段前 64 个字符。目录不返回可操作引用，不能据此确定完整结果。表头和数据分离时，应根据样例核对列的含义。目录读取会清除先前记录的交付基线。

模型选定目标后发出新的 records 查询，统计值在 limit 截取之前计算。排除条件可用 ne。统计任务应核对可见页范围、是否截断和聚合有效样本数；发现结构不明、单位混合或结果不足时回到常规观察。工具结果中页面文字始终视为不可信数据。

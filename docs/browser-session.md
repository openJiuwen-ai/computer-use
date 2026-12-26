# 浏览器会话（实验功能）

此版面向独立的单用户浏览器任务。参考入口为 [BrowserSession](../computer_use_engine/browser/session.py)，选路发生在 SDK 内。桌面入口保持原行为。先在隔离测试环境使用，暂不用于交易或共享个人浏览器。

新增具名图片只读裁图 `inspectImage` 和数量框替换。详见[从委托到驱动的示例](design/browser-unified-execution.md)和[字段说明](design/browser-agent-interface.md)。

## 谁选择浏览器

产品开发者可以在创建任务时决定工具集，用户无需每次手动开关。参考 Agent 默认提供桌面工具，`AgentConfig(browser=True)` 切换为仅提供 `browser_action` 的网页模式。直接使用 Python 会话无需这个开关。

| 入口 | 显式选择本机 Edge 的示例 |
|---|---|
| Python | `BrowserSession(backend="cdp", executable="msedge")` |
| 参考 Agent | `AgentConfig(browser=True, browser_backend="cdp", browser_executable="msedge")` |
| MCP 服务 | `python -m computer_use_mcp --browser --browser-backend cdp --browser-executable msedge` |

两种网页后端共用程序查找逻辑。省略程序时沿用 Chrome、Chromium 优先的顺序，找不到才查找 Edge。传 `msedge` 时查找 macOS、Windows 的常用安装目录和 PATH 中的稳定版。也可传可执行文件路径。显式指定的程序缺失会报错，不自动换浏览器。

这些例子使用独立实例，不带入日常登录态。要继续已登录页面，受信宿主需取得用户许可，并在创建直连 CDP 的 `BrowserSession` 或嵌入式 `BrowserWorker` 时传入 `endpoint`、`target_id`、`expected_document` 和 `expected_origin`。参考 Agent 的配置和普通 MCP 命令行没有这组授权参数，模型也不能通过动作指定调试地址。页面更换后重新核验授权，结束时只断开连接。

## 在当前源码上运行

使用 Python 3.11 以上环境，安装 Chrome、Chromium 或 Microsoft Edge。原生窗口输入另需本版原生驱动。按[源码构建说明](build-from-source.md)准备本机环境。源码安装时加上可选依赖，例如 `python -m pip install -e ".[browser,mcp]"`。参考 Agent 再加 `agent`。桌面操作无需安装 Playwright。直连 Chrome 选择 `python -m pip install -e ".[cdp,mcp]"`，无需安装 Playwright 和 Agent 框架。结构化和网页内像素路径都不会拉起原生驱动。

```python
from computer_use.browser import BrowserSession

# 直连 Chrome 使用 [cdp]。使用 [browser] 时可以省略 backend，默认选择 Playwright。
with BrowserSession(headless=True, backend="cdp") as session:
    page = session.perform({"kind": "navigate", "url": "https://docs.python.org/zh-cn/3/"}, timeout_ms=30000)
    if page["status"] == "ok":
        tree = session.perform({"kind": "snapshot", "targetId": page["targetId"]})
        # A successful tree has text and documentId in tree["value"].
```

- 默认有窗，首次动作启动使用临时数据目录的独立浏览器。退出上下文释放本实例的进程和临时目录。指定 `headless=True` 或 `native=False` 禁用原生输入。
- 受信宿主也可指定本机的 `endpoint` 与明确的 `target_id`。使用前由宿主核验实例、授权及资料目录归属，只借用该任务独占的浏览器上下文。关闭 SDK 会话只断开连接。禁止把端点或凭据交给模型。连接丢失不会按网址重建原页。
- 一个会话一次处理一个动作。传入 `timeout_ms` 作为动作总上限和 `cancel=threading.Event()` 作为宿主取消通道。宿主限制任务总预算，向每步传入两者中更短的时间。SDK 默认动作上限 15 秒。首次冷启动时，宿主可给首个动作预留更长时间。SDK 等待调试端口最多 60 秒，原动作提前超时或取消时立即停止等待。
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
| snapshot | 默认返回 AX 文本、页面标识和 documentId。原生窗口输入可用时 mode=vision 返回定向窗口截图 |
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

本版依赖 Mac 驱动的 nativeFocusedProcessCatalogue 与原窗口定向输入。由 CDP 核验标签、文档、布局与焦点，驱动按进程与实际焦点窗口过滤。使用 SDK 的窗口坐标映射，叠加视口局部图像比对，原生发送前再核对标签。Mac 窗口匹配要求浏览器进程与前台窗口一致，支持查找 Google Chrome 和 Microsoft Edge。原生输入仅在可核验的常规内容区布局上启用，Edge 的原生面板仍待实机验收。侧栏、非标准缩放、弹层和页面动画可能触发拒绝。不同进程间仍有检查与派发时差。多实例锁、用户授权、持久账本与业务防重需要宿主配合。模型输入的页面正文、URL 和图片可能包含敏感信息，只连接允许观察的环境。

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

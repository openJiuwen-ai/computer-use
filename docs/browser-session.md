# 浏览器会话（实验功能）

此版面向独立的单用户浏览器任务。参考入口为 [BrowserSession](../computer_use_engine/browser/session.py)，选路发生在 SDK 内。桌面入口保持原行为。先在隔离测试环境使用，暂不用于交易或共享个人浏览器。

## 在当前源码上运行

使用 Python 3.11 以上环境、已安装的 Google Chrome 和本版原生驱动。按[源码构建说明](build-from-source.md)准备本机环境。源码安装时加上可选依赖，例如 `python -m pip install -e ".[browser,mcp]"`。参考 Agent 再加 `agent`。桌面操作无需安装 Playwright。纯结构化路径不会拉起原生驱动。

```python
from computer_use.browser import BrowserSession

with BrowserSession(headless=True) as session:
    page = session.perform({"kind": "navigate", "url": "https://docs.python.org/zh-cn/3/"}, timeout_ms=30000)
    if page["status"] == "ok":
        tree = session.perform({"kind": "snapshot", "targetId": page["targetId"]})
        # A successful tree has text and documentId in tree["value"].
```

- 默认有窗，首次动作启动临时独立 Chrome。退出上下文释放本实例的进程和临时目录。指定 `headless=True` 或 `native=False` 禁用原生输入。
- 受信宿主也可指定本机的 `endpoint` 与明确的 `target_id`。使用前由宿主核验实例、授权及资料目录归属，只借用该任务独占的浏览器上下文。关闭 SDK 会话只断开连接。禁止把端点或凭据交给模型。连接丢失不会按网址重建原页。
- 一个会话一次处理一个动作。传入 `timeout_ms` 作为动作总上限和 `cancel=threading.Event()` 作为宿主取消通道。宿主限制任务总预算，向每步传入两者中更短的时间。SDK 默认动作上限 15 秒。有模型识图的场景需按实际延迟配置。
- MCP 使用 `python -m computer_use_mcp --browser --browser-timeout-ms 120000`，纯结构化模式可换用 `--browser-headless`。仅注册 `browser_action`，动作对象直接作为参数，图像为单独 PNG 内容块。参考客户端可用 `AgentConfig(browser=True, browser_timeout_ms=120000)`。方式在创建会话时固定。不要在动作间重新启动 MCP 进程。

## 从结构化操作到图像补点

| 动作 | 字段和行为 |
|---|---|
| navigate / newPage | url 使用 HTTP(S)。newPage 可省略地址。打开新页只能由新动作发起 |
| tabs / switch / closePage | switch 需要 targetId。closePage 只关闭本次显式打开且有可返回原页的标签 |
| snapshot | 默认返回 AX 文本、页面标识和 documentId。mode=vision 返回定向窗口截图 |
| locate / waitFor | 通过 target 获取文字、值、区域，或等待出现。区域使用网页坐标，不可直接用于原生操作 |
| type | target 和 text，使用表单填入语义。登录、验证码等交还用户 |
| click / drag | target，拖动另需 to。目标支持 role + name、text + query、selector + query 或已观察的视觉点 |
| continue | continuation 和 x、y，拖动另需 to 中的 x、y。坐标为 SDK 原图的像素，不能用缩略图、屏幕坐标或网页坐标代替 |

以礼盒测试页为例，先通过 `{"kind":"type","target":{"by":"selector","query":"#draft"},"text":"给小林"}` 填写。然后发送 `{"kind":"click","target":{"by":"role","role":"button","name":"深蓝色"}}`。缺少对应 DOM 目标且确认未派发，才会进入原生观察。已有目标禁用、不可见、歧义、取消、超时或可能已经派发时，均不自动补点。显式限定 `mode=dom` 可禁用本次备选。

1. `needs_grounding` 表示尚未点击。客户端查看 Python 回执的 `imageBase64` 或 MCP 图像块，确认目标符合原意且允许操作。没有有效点就停下。
2. 使用 `{"kind":"continue","continuation":"回执中的一次性令牌","x":整数,"y":整数}` 续接。沿用 actionId、原始截止时间和取消状态。模型等待计入同一预算。中途另一项新操作会使这份依据失效。旧令牌和重复动作编号不能重放。
3. 明确需要视觉定位时也可以先发 `{"kind":"snapshot","mode":"vision"}`，随后给 click 的 target 传 `by=vision`、`screenshotRef`、x、y。这是两项独立动作。不能拿需要续接的截图绕过原动作期限。
4. 下一步重新走结构化读取，例如 locate 读取 `#draft` 和 `#result`。有目标页约束时，传上一次观察的 targetId 和 documentId。刷新后旧文档依据失效。
5. `attempts` 保留每条路线的派发与清理事实。`dispatched` 说明输入已送出，业务效果仍要单独查验。发生部分输入、效果未知、写后观察缺失或清理异常时，保留已知结果，禁止盲目重试。清理不明时停用本会话的后续原生写入。

## 边界和复验

本版依赖 Mac 驱动的 nativeFocusedProcessCatalogue 与原窗口定向输入。由 CDP 核验标签、文档、布局与焦点，驱动按进程与实际焦点窗口过滤。使用 SDK 的窗口坐标映射，叠加视口局部图像比对，原生发送前再核对标签。当前只支持可验证的常规 Chrome 内容区布局。侧栏、非标准缩放、弹层和页面动画可能触发拒绝。不同进程间仍有检查与派发时差。多实例锁、用户授权、持久账本与业务防重需要宿主配合。模型输入的页面正文、URL 和图片可能包含敏感信息，只连接允许观察的环境。

在空闲、解锁的 Mac 桌面运行以下脚本，各选新的空输出目录。保持 Chrome 为前台。页面不提交订单。颜色识别由测试程序完成，只代表机制验证。

```sh
python tests/manual/browser_same_page.py --output /tmp/cua-browser-page
python tests/manual/browser_mcp.py --output /tmp/cua-browser-mcp
python -m pytest -o addopts='' tests/unit_tests/test_browser_session.py tests/unit_tests/test_browser_adapter.py tests/unit_tests/test_mcp_browser.py tests/unit_tests/agent/test_browser_agent.py tests/regression/test_browser_adapter_chrome.py
```

[礼盒页面](../tests/manual/browser_gift.html)也可单独用浏览器打开。Windows 本次未做原生验收，缺少焦点窗口能力时按不可用返回。禁止以不受约束的全局点击代替。

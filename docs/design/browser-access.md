# 接入用户已登录的 Chrome 或 Edge

## 1. 背景与问题

用户要在已登录的商城里搜索礼物。独立浏览器没有日常登录状态，直接按网址重开还可能丢掉草稿。宿主需要明确这次任务可以访问哪个站点、是否必须使用已有资料，以及执行结束时应该保留哪个标签。

## 2. 目标与非目标

一次授权只能绑定一个任务。站点交互从获准的 HTTPS 首页开始，支持同一注册域内的导航、观察、切换任务标签、点击和输入。只读任务可以明确列出允许访问的页面。SDK 不复制登录凭据，不代替用户登录，不自动接管其他标签。

## 3. 业界调研

[Chrome 扩展调试接口](https://developer.chrome.com/docs/extensions/reference/api/debugger)允许扩展连接指定标签。用 [Chrome 本机消息](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)或 [Edge 本机消息](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/native-messaging)连接 SDK 后，可沿用日常资料，无需开启浏览器全局调试端口。扩展具备调试权限，安装时需要确认其来源。

## 4. 方案设计

### 宿主怎样使用

安装 SDK 的 `[cdp]` 依赖。选用 Chrome 时，在同一 Python 环境运行以下命令。Edge 把 `chrome` 换成 `msedge`。

```sh
python -m computer_use_browser.extension.install --browser chrome
```

按浏览器管理策略，在扩展管理页加载命令输出的目录。浏览器负责启动本机程序。首次访问时可允许本次、记住本站、允许所有网站或拒绝。记住的网站许可和宿主对本次任务的授权各自生效。

```python
from computer_use.browser import BrowserAccess, BrowserSession

# 用户已经批准在该网站执行任务，站点和是否要求登录态由宿主决定。
home = "https://www.jd.com/"
access = BrowserAccess.for_site(home, require_existing=True, channel="chrome")
with BrowserSession(backend="cdp", access=access) as session:
    opened = session.perform({"kind": "navigate", "url": home}, timeout_ms=75000)
    if opened["status"] == "ok":
        snapshot = session.perform({"kind": "snapshot"})
```

`require_existing=True` 要求使用日常资料。SDK 优先尝试已连接扩展，没有扩展时检查宿主获准的本机 CDP 连接。没有可用连接时返回原因。公开查询可传 `False`，在开始时没有扩展就使用独立实例。扩展拒绝后绝不切换通道继续尝试。使用已有资料不保证目标网站仍处于登录状态。

只需查看已批准的页面时，宿主可以传入 `BrowserAccess(pages=approved_pages, browser="chrome", ttl_seconds=300)`。该模式使用获准的本机 CDP 连接，限制导航地址和可用动作。只读范围不能升级为交互范围。

### 连接、标签与执行

```mermaid
flowchart TD
    A[宿主核准站点和任务] --> B{扩展已连接？}
    B -- 已连接 --> C{扩展允许该站点？}
    C -- 允许 --> D[绑定日常资料中的任务标签]
    C -- 拒绝 --> E[返回用户]
    B -- 未连接 --> F{必须沿用日常资料？}
    F -- 是 --> G{获准的本机 CDP 可用？}
    G -- 是 --> D
    G -- 否 --> E
    F -- 否 --> H[启动独立浏览器]
    D --> I[复核站点、文档和控件]
    H --> I
    I --> J[执行并读回原页面]
```

扩展在当前窗口优先使用活动的精确首页，只有一个精确匹配时也能绑定。其他情况在同一资料中创建任务标签。已有页面保留原状态，退出时释放连接。用户接管过的标签保留。快照只返回允许的站内链接路径，移除查询串和片段。可见标题与评分、地图等辅助链接分别处理，避免因路径相同而丢失标题。

| 目录 | 职责 |
| --- | --- |
| `browser_adapter/extension/` | 安装、本机通信、网站许可、断连与撤销 |
| `browser_adapter/access.py`、`site.py` | 确认任务范围和有效期 |
| `browser_adapter/backends/cdp/` | 绑定页面、读取状态、检测用户输入和复核派发 |
| `computer_use_engine/browser/session.py` | 同步入口、预算、暂停、回执和清理 |

## 5. 初步实验结果

在临时 Chrome 与本机测试页检查了授权范围、页面草稿、跨站跳转、授权过期和清理。另用隔离页面验证标题链接、遮挡和点击接收者。macOS、Windows、Linux 均有 Chrome 和 Edge 的安装路径测试，实机浏览器验收限 Mac Chrome。

## 6. 风险与回滚

注册域授权覆盖其子域。用户可在扩展面板停止任务或清空许可。撤权、跨站和断连均需核查最后一个动作的实际效果，不自动重复写入。卸载时移除浏览器扩展，并在原环境执行 `python -m computer_use_browser.extension.install --browser chrome --remove`。Edge 使用 `--browser msedge`。

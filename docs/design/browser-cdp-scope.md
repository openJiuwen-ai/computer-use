# 附录 · 直连 CDP 能做什么，AX 用在哪里

范围为 2026-12-22 的 computer-use 开发工作区。下文按源码说明能力边界，产品验收另计。

在 [The Met 贺卡页](https://store.metmuseum.org/pucci-bushes-berries-and-birds-holiday-cards-80057531)，假设用户想知道普通价是否低于 25 美元、最上方的红鸟朝哪边、盒里有几个信封。Chrome 的网页无障碍树（AX）给出普通价 23.95 美元和会员价 20.36 美元，图片名称只写了商品名。查看首图能认出红鸟朝左，展开 Details 后再读 AX 能核对 15 个信封。这是独立驱动的网页定向检查，首图取自视口截图，未用它证明 `inspectImage` 或产品自动切换已通过。

## 一次结构化点击怎么发生

1. **读页面。** 两个后端都通过 Chrome 调试协议（CDP）的 `Accessibility.getFullAXTree` 读取网页 AX。复用的是浏览器端快照逻辑。桌面 CUA 的系统无障碍树没有这套标签、文档和网页节点标识。
2. **给模型编号。** `browser_adapter/refs.py` 按层级输出角色、名称和禁用、勾选、展开等状态，跳过可编辑区的值子树。文本约限 2.4 万字符，`truncated=true` 时不能据此断言某项不存在。SDK 保存控件对应的网页节点 `backendDOMNodeId` 和上级分组。此次 Details 从展开前的 `e36` 变为重读后的 `e35`，每次都要配套使用最新的 `snapshotId` 和编号。
3. **复核再操作。** 按编号点击前，SDK 校验文档、主帧，用 `Accessibility.getPartialAXTree` 核对原节点、名称、角色、分组及链接地址或勾选等状态。再由 `controls.py` 在隔离环境中检查实际网页元素、可见性、禁用状态和点击点的接收者。匹配后经 `Input.dispatchMouseEvent` 按下并释放。旧引用、遮挡或状态变化会停止输入。点击回执能说明事件是否发出，任务结果还要从展开后的内容核对。

## 两个后端如何分工

宿主创建 `BrowserSession(backend="cdp", headless=True)` 可直连本机 Chrome，选装 `[cdp]` 后通过 WebSocket 通信，无需安装 Playwright。默认 `backend="playwright"`，由 Playwright 连接 Chrome。每个会话固定一个后端，动作可以改变执行方式。SDK 不因失败临时更换后端重试。

| 动作 | 直连 CDP | Playwright 会话 |
|---|---|---|
| 导航、列出和切换标签、新开与关闭 | 管理独立 Chrome，或凭本机端点和指定标签借用。仅关闭会话主动新开且仍有返回页的标签 | 相同所有权限制，页面操作使用 Playwright |
| 快照、按 `ref` 读控件和操作 | 共享 AX 编号与 CDP 节点操作 | 也走这段自研代码 |
| 按角色、文本、CSS 定位 | 角色查 AX，文本和 CSS 查主文档与开放的 Shadow DOM。普通 `waitFor` 可轮询，旧编号不会自动换绑 | 普通目标用 Locator、可见性等待和点击预检。匹配与等待语义有差异 |
| 数量框 | 普通 HTML number 的正整数替换，范围 1–9999，还要满足页面的 min、max 和 step。输入后读回，值不符返回 unknown | 按编号时走共享逻辑。普通 Playwright 定位保留原行为 |
| 文字输入 | 普通文本框和可编辑宿主可整段替换。`entry="keys"` 仅支持空的普通文本、搜索、网址框及文本域，限 1–128 个可打印字符，每键复核焦点和已有前缀 | 普通定位用 `fill`，编号和逐键输入走共享 CDP 代码 |
| 结构化拖动 | 普通定位目标返回 `unsupported_action` | 普通定位目标可用 `drag_to`，不支持编号拖动 |

因此仅对比两个后端按编号点击的耗时，无法说明自研定位与 Playwright Locator 谁更快。比较时应同时记录后端、定位类型和页面读回结果。

## 什么时候可以看图或补点

- **看商品图。** 本次新增的 `inspectImage` 使用具名图片的当前编号 `iN`，针对可核验的 HTML 图片，必要时滚动，返回视口内裁图和 `clipped` 标记。裁图仅供观察，没有点击凭据。看不到的部分应保留为未知。
- **点画布。** 当 `kind="click"` 且 `target.by="intent"`，SDK 在 `within` 指定的区域内先查与 `query` 同名的按钮。只有确认区域为 Canvas、返回 `no_dom` 且未派发输入，才可给出局部图和 `needs_grounding`。模型用 `continue` 补点或用 `discard` 放弃。续接沿用原动作编号、截止时间和取消信号。SDK 重新核对页面、画布、像素和命中点，随后只在网页内点击。下一步可继续读 AX。
- **用桌面。** 有窗且允许原生输入时，普通非编号点击等动作返回 `no_dom` 且未派发，才可自动评估原生路线。指定 `mode="dom"` 会关闭自动补点。需验证前台标签、窗口和网页像素。当前浏览器桥接只接受网页内容区内的点，不能据此承诺操作地址栏或系统弹窗。无头会话禁用原生输入。
- **停止。** 多个候选、旧引用、禁用、遮挡、敏感输入或已部分派发都不能自动改用坐标重做。派发结果不明时先核对业务状态。

## 增量实测与边界

- 直连 CDP 与 Playwright 已支持长快照分页。真实 Met 珠宝列表两段读到 221 个控件与 52 张图片，首尾同名 Quick view 定位不同。末尾三张懒加载图片都取得完整裁图。页面分页、虚拟列表仍需另外操作。
- 在独立无头 Chrome 使用 1360 × 1000 窗口。滚动后按文档坐标核对中心命中，防止误读轮播换图、占位图和窄边。采样仍可能漏掉小遮挡。真实站遇到缩略图被拒时，执行者可以打开详情重新看图。
- 宿主的模拟核单仅用于单独的试验实例。跨帧、结构化拖动、断线恢复和实际商户授权仍需扩充验证。默认后端保持不变。

源码入口为 `browser_adapter/{page,refs,controls}.py`、`browser_adapter/backends/{cdp,playwright}/` 和 `computer_use_engine/browser/{session,native}.py`。

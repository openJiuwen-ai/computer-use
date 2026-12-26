# Codex、Claude 和 agent-browser 如何操作网页

> **调研时间为 2026 年 12 月 18 日。** 复跑脚本、截图和事件原始记录另存于离线调研包。 下文按当时版本记录，文中拟议的引用和直连 CDP 已进入后续试点。当前接入方式见[整体设计](browser-unified-execution.md)。

**评审结论**　建议用浏览器 AX 和 DOM 定位普通控件，保留网页局部图、命中检查与系统窗口输入。直连 CDP 值得作为可替换后端推进。把网页 AX 做好与移除 Playwright 是两项可以独立决策的工作。

[主 Agent 的入口](browser-unified-execution.md) · [调用示例](browser-execution-examples.md)

## 1. 先回答“AX 加执行管理够吗”

在下面的真实浏览器截图里，任务都是选深蓝色。网页只向辅助技术公开了一个名为“礼盒颜色画布”的区域。页面脚本调换了色块，文档、节点、位置、接收者和可访问名称全部没变。

| 第一次观察 | 同一块画布重绘后 |
|---|---|
| ![深蓝色在右侧](../assets/browser-canvas-before.png) | ![深蓝色在左侧](../assets/browser-canvas-after.png) |

**只给执行器相同的 AX，它没有依据选择相反的点。** 即使预算、防重和窗口校验都完美，仍会缺少“蓝色究竟在哪一边”这条信息。这个反例针对没有公开子控件的网页。若网站把每种颜色暴露成命名选项，结构化定位就足够表达目标。

在 40 次同文档对照中，完整 AX 树排序后哈希全部不变，截图像素全部改变。两组各做 10 个负例和 10 个正例，每次只点一次。沿用之前的点位，合计 20 次全部错选红色。重读截图后选择，另外 20 次全部选中深蓝色。由程序识别色值，未测模型准确率。最后一次校验到输入之间仍有竞争窗口。

| 问题 | 该由什么回答 |
|---|---|
| “礼盒乙”下面的“选择”是哪一个 | 浏览器 AX 的层级、角色和名称，必要时结合 DOM |
| 还是刚才那个按钮吗 | 会话、标签、文档、帧和节点身份，加语义复核 |
| 它能接到点击吗 | 布局、滚动、禁用状态和实际命中对象。透明遮罩可能不改变截图 |
| 色块本身在哪 | 有子控件就按子控件定位。只有图案时补局部图，重绘后舍弃旧点 |
| 点击后到底选中了什么 | 再读页面选中项、草稿和事件计数。派发成功无法证明业务结果 |

## 2. Codex 浏览器的三种入口

本机分析对象是浏览器插件 `26.1212.32238` 的客户端与服务脚本。调用证据来自 12 月 17 日内置浏览器对照，12 月 18 日重新校验服务脚本并比对上游发行包。下表描述这个版本和这条使用路径。不同部署中开放给模型的方法可能不同，参见 [Codex 浏览器说明](https://developers.openai.com/codex/app/browser/)。

| Agent 可见入口 | 服务如何处理 | 最后怎样产生效果 |
|---|---|---|
| `tab.getAXState()`、`tab.click(index)`、`typeText` | 服务按帧请求 `Accessibility.getFullAXTree`，结合 `DOMSnapshot.captureSnapshot` 的节点信息，建立数字索引。动作时解析节点、滚动和检查命中 | 正常点击走指针输入。部分受限的普通左键单击还有程序化激活分支 |
| `tab.playwright.domSnapshot()`、`getByRole(...).click()`、`fill` | 在页内实例化 `PlaywrightInjected.InjectedScript`。快照走 `incrementalAriaSnapshot`，定位器走选择器解析 | 在跟踪的点击路径上，服务自己的 `clickLocator`、指针动作和 `clickPoint` 决定怎样输入 |
| `tab.getScreenshot()`、`getAXStateAndScreenshot()`、`click([x,y])` | 截取标签画面，调用者给出图上目标 | 网页坐标可交给服务的 CDP 指针输入。此处没有证据表明调用了系统鼠标 |

```text
模型或调用脚本 → tab API → 浏览器服务 → 指定标签和帧
                           ├─ 原生 AX + DOM 元数据 → 数字索引 → 节点求点与命中检查
                           ├─ 注入脚本 → ARIA 快照、按角色或嵌套范围定位
                           └─ 标签截图 → 图上坐标
                                        ↓
                      服务侧输入策略 → 浏览器事件 → 读回网页
```

举例，两个同名按钮可以靠上次观察的编号区分，也能在定位器里限定父组。以下只演示后一种方式。

```js
await tab.playwright.getByRole("group", {name: "礼盒甲"})
  .getByRole("button", {name: "选择"}).click()
```

**证据到哪一层**　[公开仓库](https://github.com/openai/codex/blob/ad154261c00d36014c6224c2ccedfca0832681e0/codex-rs/config/src/browser_use.rs#L7-L22)可核对配置。[公开缺陷 #30968](https://github.com/openai/codex/issues/30968) 提供了注入脚本与增量快照的线索。[ifuryst 的分析](https://www.ifuryst.com/blog/2026/open-browser-use/)从客户端追到内置浏览器。以上资料不足以识别本机服务的具体实现，因此进一步做了下列静态比对和独立页面事件验证。没有把其他版本的故障当成本机行为。


### 2.1 复用了哪些 Playwright 能力

提取服务脚本中名为 `PlaywrightInjected` 的内嵌脚本文本，与 npm 发布的 `playwright-core` 逐版比较。先核验发行包 SHA-512，把上游注入脚本统一压缩，再用 Acorn 解析两侧语法树。分析过程只读文本，未运行被分析的服务或注入代码。

| 版本 | 同名方法数 | 同名且方法语法结构一致 |
|---|---:|---:|
| 1.57.0 | 136 | 124 |
| 1.58.0、1.58.1、1.58.2 | 138 | 128 |
| **1.59.0、1.59.1** | **148** | **145** |
| 1.60.0 | 146 | 137 |
| 1.61.0 | 146 | 132 |
| 1.62.0 | 142 | 125 |
| 1.63.0 | 142 | 120 |
| 1.64.0 | 142 | 113 |
| 1.65.0 | 141 | 108 |

方法按名字去重，重名只保留最后一个定义。指纹比较节点种类、运算、常量和静态属性名等，忽略局部变量名。1.59 两个版本的上游注入脚本在此处理后完全相同。其 72 个长度至少为 24 的不同字符串在本机样本中全部出现，本机共有 73 个。`incrementalAriaSnapshot`、`querySelectorAll`、`fill`、`checkElementStates`、`expectHitTarget` 等方法的归一化结构一致。三个差异是 `showActionTitle`、`previewNode` 和 `_generateSelectors`。

**强证据支持本机 Codex 复用了 Playwright 页面注入实现，最接近样本中的 1.59 系列。** 完整脚本哈希没有一个相同。无法据此断定精确依赖版本、完整 Playwright 服务是否随包运行，或所有入口都执行其等待及命中检查。内嵌一个方法和某次点击实际调用它是两件事。

[上游注入源文件](https://github.com/microsoft/playwright/blob/v1.59.0/packages/injected/src/injectedScript.ts)

### 2.2 同一按钮，三条路为何产出不同结果

事件页在“查看详情”按钮上盖了一个普通元素。按钮和遮罩分别记事件并更新状态栏。先做三组独立对照，再用带记录区的页面看实际接收者。测试页不对外提交。

| 入口 | 观察到的最终状态 | 解释 |
|---|---|---|
| Codex，按 AX 编号点普通保存按钮 | 按钮收到完整指针序列，`isTrusted=true` | 正常点击对照 |
| Codex，按 AX 编号点被遮挡的按钮 | 三组都激活下层按钮。事件页只记一次 `click`，`isTrusted=false` | 与服务中有条件的程序化 `element.click()` 分支吻合 |
| Codex，按角色定位被遮挡按钮 | 三组都点到遮罩。事件页记录完整指针序列 | 确认目标名字不保证实际接收者相同 |
| 独立 Chrome，原版 Playwright 1.65.0 | 定位器等待超时，未激活目标 | 与其[接收事件检查](https://playwright.dev/python/docs/actionability)相符 |
| 独立 CDP，输入前核实命中 | 遮罩与目标不符，零派发 | 作为 SDK 默认策略。禁止自动改点被遮挡的下层按钮 |

[事件可信标记的含义](https://developer.mozilla.org/en-US/docs/Web/API/Event/isTrusted)。事件序列能排除部分解释，无法单独还原调用栈。后三种点击属于独立对照，不能当作同一动作的连续重试。没有证据说明 Codex 产品总会自动按编号、定位器、视觉的顺序切换。

### 2.3 怎样复核这次静态分析

新建临时目录，放入离线调研包的 `packs.py` 和 `stronger.cjs`，自行指定合法取得的同版服务文件。材料不含产品源码、浏览器资料或发行二进制。先比对服务 SHA-256，应为 `14a34065a3f30dc3e71601a847ab7688807bba9a6285f911cd8cb7d9b0c96a4a`。本次静态位置表用 Unicode 码点计数，对比脚本中的字符串下标是 JavaScript UTF-16 偏移，且选取的锚点不同。

```sh
npm install --ignore-scripts --no-save acorn@8.15.0 esbuild@0.25.12
python3 packs.py 1.57.0 1.58.0 1.58.1 1.58.2 1.59.0 1.59.1 1.60.0 1.61.0 1.62.0 1.63.0 1.64.0 1.65.0
node stronger.cjs "$BROWSER_SERVICE"
```

## 3. Claude 方案能证实到哪里

[Anthropic 公开示例](https://github.com/anthropics/claude-quickstarts/blob/9089c6a3c9cee90dcc882aacad5a7b79589d890d/browser-toolset/python/cdp_browser.py#L265-L304)的 `read_page` 在页面里查询标题、链接、按钮和表单控件，用可见文字、标签等构造便于模型阅读的行。它在当前文档中维护元素和 `ref_N` 的双向关系。这个实现并未在这里调用浏览器原生 AX 树。

[点击实现](https://github.com/anthropics/claude-quickstarts/blob/9089c6a3c9cee90dcc882aacad5a7b79589d890d/browser-toolset/python/cdp_browser.py#L226-L240)接受引用或坐标。引用先解析成点，过期会要求重读，再经 CDP 发送指针移动、按下、释放。导航会丢掉文档内映射。这个简明示例有利于理解接口，不能直接当成 Claude Chrome 商业扩展的完整后端。

第三方曾分析 [Claude Chrome 1.0.56](https://gist.github.com/sshh12/e352c053627ccbe1636781f73d6d715b) 和 [1.0.59](https://gist.github.com/eryet/af0cafd6f94a9bcfbc3658b9c498ff6c)，记录了扩展脚本读页以及通过 `chrome.debugger` 使用 CDP 的路径。这些材料仅作历史旁证。此轮没有安装或实跑 Claude 扩展。


## 4. agent-browser 去掉 Playwright 后靠什么

对照官方发布包和源码，固定在 [agent-browser 0.45.1 · d0f0613](https://github.com/vercel-labs/agent-browser/tree/d0f06133e8e30f699c6ac7d435e4dd04c899beea)。下图只讲本次测试的 Chromium 原生后端。

```text
CLI 或 MCP → Rust 守护进程 → CDP 会话
  snapshot  → 每帧读 AX → DOM 补扫交互项 → 保留分组和状态 → 发 @eN
  click @eN → 解析原节点 → 核对文档与帧 → 求可见点和命中对象 → 浏览器输入
  看图点选   → 截图 → 调用者定位 → 发送图中对应坐标 → 重新读取网页
```

[快照源码](https://github.com/vercel-labs/agent-browser/blob/d0f06133e8e30f699c6ac7d435e4dd04c899beea/cli/src/native/snapshot.rs#L1023-L1075)和[引用解析](https://github.com/vercel-labs/agent-browser/blob/d0f06133e8e30f699c6ac7d435e4dd04c899beea/cli/src/native/element.rs#L1579-L1646)解释了按编号操作为什么能工作。它还需要[求点与命中检查](https://github.com/vercel-labs/agent-browser/blob/d0f06133e8e30f699c6ac7d435e4dd04c899beea/cli/src/native/click_point.rs#L450-L493)和[鼠标事件派发](https://github.com/vercel-labs/agent-browser/blob/d0f06133e8e30f699c6ac7d435e4dd04c899beea/cli/src/native/interaction.rs#L1367-L1433)。**移除 Playwright 后，这些职责由项目自己承担。**

在本机真实 CLI 跑了三类页面。完整快照能看出“礼盒乙”下的“选择”，只保留交互项的快照丢了分组。`@e5` 代表整个画布，正反两页快照文本与编号表相同，两次按号点都报成功，读回却一次深蓝、一次红色。另做独立的看图选点对照，两页均为深蓝色。

还有两点值得直接写入 SDK 设计。其一，替换唯一同名节点后，旧引用在本例触发了新节点的回调。涉及写入应要求重新观察。其二，`aria-disabled=true` 在快照中显示禁用，按号点击仍触发了本例的回调。统一的禁用规则应在输入前生效。

## 5. 为什么不能直接复用桌面 AX 的编号

Chrome 维护网页语义并向操作系统的辅助功能接口公开信息，可参见 [Chromium 的实现说明](https://chromium.googlesource.com/chromium/src/+/HEAD/docs/accessibility/browser/how_a11y_works.md)。两侧经常能看到一样的名称。问题在于每个编号指向谁，以及什么时候失效。

在独立有窗 Chrome 内打开两个同名同网址标签，页面内分别标“样品甲”和“样品乙”。本轮使用已有权限的 Mac 源码开发驱动，关闭全局输入。Playwright 负责实验布置与读回，桌面观察和最后一次点击走现有 CUA SDK。

| 观察时间 | 桌面 CUA 窗口号 | 桌面树中能读到的内容 | 浏览器 CDP 可确认的文档 |
|---|---:|---|---|
| 打开甲 | 0 | 样品甲 | 甲文档 `bb05d3d8` 可见 |
| 切到乙 | 0 | 样品乙 | 乙文档 `f6be2181` 可见，同时能读到隐藏的甲文档 `bb05d3d8` |
| 切回甲 | 0 | 样品甲 | 甲文档号仍为 `bb05d3d8` |

表中字母数字是实验存档中的截短标识。回到甲时，桌面树能读出两个礼盒分组及各自的“选择”。用当次桌面编号 30 点击礼盒乙，SDK 回执为 `macos.windowDirected.v1 / dispatched`，甲读回礼盒乙，乙仍是待选。**这证明现有桌面定位和窗口输入可以用于当前网页。** 该回执不能证明使用了 AXPress，也不能证明系统窗口号能在切换后继续指向甲。本例两侧都没有独立的色块子控件。

在具备 SDK、已授权源码驱动、桌面环境和 Playwright 的 Mac 上，从离线调研包的 `desktop` 目录运行 `python3 check.py event.html new-run`。脚本创建隔离资料目录并只在指定测试窗口点一次，输出目录必须尚不存在。未做 Windows 或独立安装包验收。

| 开发内容 | 已有基础 | 要新增的部分 |
|---|---|---|
| 观察 | [桌面编号与原生绑定](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/computer_use_engine/interaction/read/accessibility/snapshot.py#L161-L238)、[网页 CDP 读取](https://gitcode.com/openJiuwen/computer-use/blob/13bdf39cc9a66467769b50c4f78287aedcd71cc9/browser_adapter/page.py#L114-L131) | 网页保留父组、勾选、展开、禁用等，按子树截断，保留任务相关祖先，避免回传密码值 |
| 引用 | 可复用编号展示习惯与敏感值规则 | 以快照限定 `ref`，后台映射到会话、标签、文档、帧和 `backendDOMNodeId`。检查节点仍连接，语义没变 |
| 执行 | 复用引擎的预算、取消、派发回执、原生窗口校验 | 将引用交给具体后端，验证滚动、命中、焦点。结构化条件不满足时判断是否允许补图 |
| 交付 | 原有动作入口和主 Agent 委托 | 新旧客户端协商引用支持，旧客户端继续按名称操作。宿主负责跨委托保活，SDK 拒绝过期目标 |

例如未来快照返回 `S1` 且礼盒乙按钮编号为 `e8` 时，执行者可以提交下列**提议中的动作**。若刷新后再发，应明确返回引用过期、未派发，要求重新读取。今天的 MCP 服务不接受这些新增字段。

```json
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S1","ref":"e8"}}
```

## 6. 直连 CDP 是否值得接入

**普通主文档控件可以进入 SDK 试点。保留 Playwright 处理复杂网页。** 当前 PR 与三路原型仍由 Playwright 连接 Chrome。此次把独立进程的 Playwright 导入禁用，通过 WebSocket 直连隔离 Chrome，结束时检查进程模块表。对照组用 Playwright 1.65.0。两组共享 CDP 预检，差异主要在后续定位和输入。

| 能力 | 直连 CDP 组 | Playwright 组 |
|---|---|---|
| 普通按钮 | AX 找到所属组，后端节点求几何位置，检查命中，再发鼠标事件 | 同样预检后按父组和角色调用 Locator |
| 输入框 | 聚焦并核对焦点，选中旧值，用 `Input.insertText` 写入 | `Locator.fill` |
| 画布 | `Page.captureScreenshot` 取图，程序选点后发指针输入 | `page.screenshot` 与 `page.mouse.click` |
| 每轮检查 | 10 轮，每轮 15 项均符合预期 | 10 轮，每轮 15 项均符合预期 |

同址错页、遮挡、失效引用和禁用必须拒绝。模拟保存后丢回执时只保存一次。检查包含负例，没有测量速度优势。初版两组都栽在滚动后的坐标上，修正为使用视口坐标校验命中并派发后通过。

先打通只读和引用校验。再按会话开关放开普通控件输入，测试中对同一份可重置页面分别运行两个后端，实际业务每个动作只选一个。下一轮需覆盖跨域帧、开放 Shadow DOM、缩放、富文本、组合输入、取消时竞争和掉线后的不确定结果。验证条件相同后再比冷启动、资源占用、P95、误拒和误点。目前没有性能或全量替换依据。

<a id="browser-support"></a>

## 7. 能启动哪些浏览器，能否接着用户的页面做？

**打开浏览器、沿用登录态、保留原标签是三个不同的承诺。** 例如，独立窗口要重新登录。在用户的浏览器里新开同站标签可能已有登录态，但先前表单里的草稿仍在原标签。下表按产品公开说明区分入口，前文的旧版本实测范围不变。

| 产品或项目 | 独立实例或支持的浏览器 | 接入已有环境 |
|---|---|---|
| [Codex 桌面端的内置浏览器](https://developers.openai.com/codex/app/browser/) | 使用独立浏览器资料 | [桌面扩展](https://learn.chatgpt.com/docs/chrome-extension)可操作 Chrome、Edge、Brave、Opera、Vivaldi 的已有标签 |
| [Claude Code 浏览器集成](https://code.claude.com/docs/en/chrome) | 列出 Chrome、Edge 等 Chromium 浏览器 | 通过扩展使用用户的浏览器。[Claude in Chrome 帮助](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome)仍限定 Chrome，不能把不同入口的支持范围混用 |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp#configuration) | 可选 Chrome、Edge、Firefox、WebKit | 扩展连接现有实例限 Chrome 和 Edge，也可传 CDP 地址 |
| [Browser Use](https://docs.browser-use.com/open-source/all-parameters) | 自动查找 Chrome、Chromium 或 Edge | 可指定 CDP 端点。使用资料副本不保证保留原文档 |
| [OpenClaw](https://docs.openclaw.ai/tools/browser) | 单独管理 Chrome、Brave、Edge 或 Chromium 的资料目录 | 另设用户浏览器接入方式 |
| [agent-browser](https://agent-browser.dev/engines/chrome) | 以 Chrome / Chromium 为主，另有 [Firefox 的 WebDriver BiDi 实现](https://agent-browser.dev/engines/firefox) | 可通过 [CDP](https://agent-browser.dev/cdp-mode) 连接已运行实例 |
| [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp#requirements) | 明确支持 Chrome 和 Chrome for Testing | 提供[已有浏览器连接选项](https://developer.chrome.com/docs/devtools/agents/get-started/configuration/)，其他 Chromium 浏览器兼容性不作保证 |

**SDK 的选择。** [Edge 调试协议与 CDP 对齐](https://learn.microsoft.com/en-us/microsoft-edge/devtools/protocol/)，两种网页后端可复用同一套标签、文档和控件逻辑。宿主负责选择浏览器、获得用户许可，再把已授权标签交给 SDK。浏览器程序路径只决定启动哪个产品，不授予已有窗口的权限。[企业策略](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-policies/RemoteDebuggingAllowed)可能限制调试。能读写网页也不自动保证原生窗口可接管，仍须逐平台验证。

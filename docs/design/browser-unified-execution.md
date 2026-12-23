# 让浏览器和桌面助手接着做同一件事

[computer-use #25](https://gitcode.com/openJiuwen/computer-use/issues/25) · [JiuwenSwarm #7960](https://gitcode.com/openJiuwen/jiuwenswarm/issues/7960) · 2026-12-23 · SDK 方案与宿主试点

**在 JiuwenSwarm 试点中，主 Agent 用一次 `task_tool` 委托完整目标。新增给执行模型的网页工具叫 `browser_action`。** 一次正常委托可以包含多次网页操作。接入方已有自己的模型循环时，可以直接使用这个工具或同步 Python 接口 `BrowserSession.perform`。`BrowserDriver` 留在 SDK 内部。

## 一、背景与问题

用户在 [The Met 商店](https://store.metmuseum.org/the-met-neapolitan-christmas-tree-ornament-80059218) 选礼物，想把数量改成 2，看清主图飘带的配色，展开 Details 核对尺寸和包装，再算 80 美元是否够。用户明确说别加购物车、别下单。

数量和详情可以按网页控件操作。图片的无障碍名称只有商品名，没写飘带颜色。另开一个同网址的标签看图，原标签刚填的数量就没有保证。更麻烦的是，网站加载图库时还会重排控件。首轮实测同一页的 `e30` 一度指向 Details，稍后却指向 Add to Bag。**复用旧编号、换标签或把未知结果再执行一遍，都可能把浏览变成误操作。**

## 二、目标与非目标

- 一个执行者保管任务、页面和证据。每步优先找可操作控件。只需看图时不点击，确实要点画布时允许原动作补点，下一步重新读控件。
- 宿主给出任务权限和停止条件。SDK 校验目标、取消、每个动作的剩余时间与派发状态。任务最终按页面读回结果验收。
- 挂件同题对照止于加购前。扩展验收在真实商城止于结算预览，仅在公开演示商城模拟提交。登录与核单由宿主协调，未覆盖真实验证码、支付、跨进程恢复或任意系统弹窗。

## 三、业界调研与取舍

[Chrome Accessibility](https://chromedevtools.github.io/devtools-protocol/tot/Accessibility/) 可以按网页读取节点、查找角色和复核局部树。[agent-browser](https://github.com/vercel-labs/agent-browser) 把快照和短引用交给模型，降低拼接选择器的负担。[Playwright](https://playwright.dev/python/docs/actionability) 提供定位、等待与可操作性检查。

选择由 SDK 自己维护页面身份、短引用和输入记录。直连 CDP 与 Playwright 共用网页无障碍快照和按编号操作。会话开始时由宿主选一个后端，默认仍为 Playwright，本次试点选 CDP。这样既能独立验证直连实现，又保留复杂定位和结构化拖动的兼容入口。两个后端的编号点击会经过相同代码，不能用这种耗时判断谁的定位更快。

## 四、方案设计

### 4.1 谁调谁，参数在哪里

**第一步，主模型委托整件事。** 下面是工具调用示例，省去宿主生成的调用标识。`subagent_type` 是执行者，`task_description` 保留原值、完成条件和禁止事项。任务描述由主模型组织，用户只说需求。

```json
{
  "name": "task_tool",
  "arguments": {
    "subagent_type": "cua_agent",
    "task_description": "在 https://store.metmuseum.org/the-met-neapolitan-christmas-tree-ornament-80059218 把数量改为 2，看清主图底部飘带和文字颜色，展开 Details 核对尺寸和包装。按普通价算两件 80 美元是否够。不计税费和运费，不加购、不下单。"
  }
}
```

旧配置告诉主模型网页交给 `browser_agent`，桌面交给 `cua_agent`。试点同时修改可见执行者、任务说明、工具参数和工厂装配，让网页与桌面可委托给同一个 `cua_agent`。模型决定要不要委托，仍可能直接抓取网页。宿主保留通用 `agent-core` 委托和清理，试点网页动作由 computer-use 执行。其他产品无需接入 JiuwenSwarm。

**第二步，执行模型逐步调用 `browser_action`。** 工具名固定，`arguments` 直接就是动作。下面按真实网页快照说明参数，S1、T、D 是为了阅读缩写的标识。调用时取本次返回的原值。

```json
{
  "name": "browser_action",
  "arguments": {
    "kind": "type",
    "targetId": "T",
    "documentId": "D",
    "target": {"by": "ref", "snapshotId": "S1", "ref": "e21"},
    "text": "2"
  }
}
```

先用 `navigate` 和 `snapshot` 打开并读页。`T` 锁定标签，`D` 锁定这次加载的文档，`S1 + e21` 指向这个快照中的数量框。下一张快照中图片为 `i1`，复测时详情为 `e26`，两条独立请求如下。

```json
{"kind":"inspectImage","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S2","ref":"i1"}}
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S2","ref":"e26"}}
```

`inspectImage` 可能滚动。只有目标和分组复核通过才能继续使用 S2。若已重读页面，用新快照重选。MCP 客户端从 `reply.structuredContent` 取状态，从 `reply.content` 取 PNG。点击详情后重新取快照核对礼盒。最后按角色核对数量，`view` 为当前快照的 `value`。

```python
action = {
    "kind": "locate", "targetId": view["targetId"], "documentId": view["documentId"],
    "target": {"by": "role", "role": "spinbutton", "name": "Qty."},
}
reply = await client.call_tool("browser_action", arguments=action)
if reply.structuredContent["status"] == "ok":
    print(reply.structuredContent["value"]["value"])  # 复测读到 "2"
```

**第三步，MCP 服务把动作交给同步 SDK。** 自带执行循环的产品可从这里接入。下面的短例真正启动直连会话，只有读到唯一数量框时才写入。`timeout_ms` 和 `cancel` 由宿主控制。代码展示的是数量这一步，其余动作沿用同一个 `browser`。

```python
import re
import threading
from computer_use.browser import BrowserSession

url = "https://store.metmuseum.org/the-met-neapolitan-christmas-tree-ornament-80059218"
cancel = threading.Event()
with BrowserSession(backend="cdp", headless=True) as browser:
    def step(action):
        reply = browser.perform(action, timeout_ms=60_000, cancel=cancel)
        if reply["status"] != "ok":
            raise RuntimeError(reply.get("reason", reply["status"]))
        return reply["value"]

    opened = step({"kind": "navigate", "url": url})
    view = step({"kind": "snapshot", "targetId": opened["targetId"]})
    refs = re.findall(r"\[(e\d+)\] spinbutton Qty\.", view["text"])
    if view["truncated"] or len(refs) != 1:
        raise RuntimeError("数量框不唯一或页面不完整，停止填写")
    field = {
        "targetId": view["targetId"], "documentId": view["documentId"],
        "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": refs[0]},
    }
    if step({"kind": "locate", **field})["value"] != "2":
        step({"kind": "type", **field, "text": "2"})
    print(step({"kind": "locate", **field})["value"])
```

**最后，SDK 引擎调用内部的异步 `BrowserDriver`。** 下面摘出调用点，`driver` 已绑定当前标签，`action` 与上面的工具参数相同，`budget` 是引擎当前动作的预算。产品不需要自行串起这三层。

```python
result = await driver.perform(
    action, timeout_ms=budget.remaining(), checkpoint=budget.checkpoint
)
```

只有确认是可补点的画布动作，且结果为 `unavailable / no_dom / notDispatched`，引擎才会在观察阶段取图，并在后续收到有效续接时派发一次。

```python
# 观察阶段
frame = await driver.observe_region(region, original)
# 续接阶段
result = await driver.click_region(
    frame, x, y, budget.remaining(), checkpoint=budget.checkpoint
)
```

上面后两次调用仅用于画布。`original` 是执行前的页面身份，`region` 是当前画布标识，`x,y` 是局部图坐标。商品图只观察，不会进入 `click_region`。[完整接口、返回字段与错误处理](browser-agent-interface.md)

### 4.2 架构图、流程图和代码目录

![架构图，主模型委托到执行者，SDK 选择网页或原生能力](../assets/browser-unified-architecture.png)

[架构图源文件](../assets/browser-unified-architecture.mmd) · 执行模型提出要做什么。引擎决定当前动作能用什么能力，驱动负责执行和报告。

![执行流程，重新识别、按证据执行、检查结果或停止](../assets/browser-unified-flow.png)

[流程图源文件](../assets/browser-unified-flow.mmd) · 分支按证据选择。读取商品图片无需先制造一次点击失败，画布选点才需要补坐标。无头浏览器不会调用真实桌面输入。

```text
computer-use/
├── computer_use_agent/              模型提示和工具装配
├── interface_adapter/mcp/browser.py  browser_action 校验、队列、图文回执
├── computer_use_engine/browser/
│   ├── session.py                   perform、选路、取消、余量和防重
│   └── native.py                    前台标签、真实窗口和坐标证据
├── browser_adapter/
│   ├── browser_driver.py            引擎依赖的内部接口
│   ├── session.py                   Playwright 兼容连接
│   ├── chrome.py · page.py          浏览器进程、标签和文档
│   ├── refs.py · controls.py        AX 快照、复核、输入及读回
│   └── backends/
│       ├── cdp/                     driver、locator、photo、region 和 pixels
│       └── playwright/              兼容定位、等待和拖动
└── os_adapter/                      系统无障碍、窗口、截图和原生驱动
```

JiuwenSwarm 的 `interface_deep.py` 决定助手名单，`browser_delegation.py` 维护委托和会话，`cua_factory.py` 把 SDK 工具连同图像返回通道交给执行者。单独升级包不能改变主模型看到的能力。

### 4.3 无障碍信息具体用在哪一步

网页 AX 是 Chrome 从页面结构和可访问性标注中计算出的语义树。桌面 AX 看应用、窗口和系统控件。两者都能描述按钮，但系统 AX 没有本次网页的文档与节点绑定。两个浏览器后端共用网页 AX。

| 时刻 | 模型看见的内容 | SDK 保存或复核的证据 |
|---|---|---|
| 读页 | `[e21] spinbutton Qty.`、`[i1] image main product photo` | `Accessibility.getFullAXTree` 生成角色、名称、层级、状态。保存原节点、祖先分组、文档和快照号 |
| 填数量 | `type` 的文本参数是 `"2"` | `getPartialAXTree` 确认仍是原控件。检查 HTML 类型、范围、步长、可见性、焦点和选区，只插入一次并立即读回 |
| 看飘带 | `inspectImage` 返回只读裁图 | AX 名称定位图片。浏览器复核原图、来源、可见区和遮挡，模型看像素判断红底白字。`clipped` 表示只看到了部分图片 |
| 展开与核对 | Details、Gift boxed、尺寸、数量 | 每次新快照淘汰旧编号。编号不表达业务身份。最终通过新编号定位数量框，读取站点当前值 |

**画布另有一条路径。** [色轮页面](https://www.aiimagecolorpicker.com/color-wheel/)能定位整块 Canvas，橙色没有单独的无障碍按钮。SDK 用 DOM 补查画布，在指定区域内用 `Accessibility.queryAXTree` 找目标。仅当区域可信、没有匹配且未派发，返回 `needs_grounding` 和局部图。模型用当前坐标补回原动作，SDK 重验同页、几何、像素和接收者，再发 CDP 鼠标事件。下一步按新快照里主题控件的编号继续。

```json
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"intent","within":"canvas-92211c87cc02","query":"bright orange on the hue wheel"}}
{"kind":"continue","continuation":"本次回执中的原值","x":290,"y":220}
```

点位只对这张图有效。多个候选、引用失效、禁用、遮挡或派发不确定时停止。已发出的写入先核对结果。新动作重新评估可用机制。真正的桌面输入还要由宿主授权，且能证明原窗口和当前标签仍然对应。

### 4.4 这次把 CDP 扩到了哪里

此前直连后端已有独立启动和显式接入、导航与标签管理、结构快照、控件定位、普通文本输入、整段富文本替换、空输入框逐键输入、Canvas 补点。此次增加了具名图片的只读观察和普通数量框的正整数替换。数量限定 1–9999 并服从页面属性，敏感字段不处理。读回不匹配按结果未知处理，不自动再填。普通结构化拖动仍依赖兼容后端。[能力矩阵与限制](browser-cdp-scope.md)

## 五、初步实验结果

2026-12-22 在 Mac 上从 WorkSwarm 新建任务页输入相同原话。两组使用同一宿主基线 `642690ff`（新组另加试点接入）、同一模型 `deepseek-flash` 和独立浏览器配置。旧组沿用 `agent-core@e6a3ba71` 的 `browser_agent` 和 Playwright MCP 0.0.78，允许模型选择视觉。新组用本地试点 `cua_agent` 和 `DirectDriver`。计时取自界面，包含推理、授权、页面加载，且受本机负载影响。

| 自然任务 | 旧组 | 新组 |
|---|---|---|
| 两件挂件，改数量、辨色、展开详情、复核总价 | 3 分 15 秒，结果正确。7 次截图调用，现场核对数量为 2、已展开礼盒信息 | 首轮 3 分 42 秒，连接中断后重新委托，答案正确但跨了页面。优化后同题新会话 44.58 秒，一次委托、同一文档完成 |
| 选明亮橙色，换主题，比较 HEX | 反复调用网页脚本，页面仍为紫红 `#EB14EB`。主模型已发起续跑，验收者在 8 分 05 秒停止，没有最终答复 | 51.08 秒，局部图补点后按控件切换。前后均为 `#E0691F`，网页根元素配色属性从 `normal` 变为 `dark` |
| 只查挂件图和价格 | 6 分 03 秒，先委托，再由主模型补读商品图，答对 | 29.64 秒，主模型直接抓页面并读图片，答对，未经过浏览器 SDK |

**怎样认定成功。** 挂件复测由主模型自行委托。数量框拒绝不适用的逐键输入，随后一次替换成功。首次裁图回到模型后，执行者用原快照的 `e26` 展开 Details，读到 3 × 2¼ × ½ 英寸和 Gift boxed。页面最终数量和 `locate` 都为 2，普通价每件 38 美元，合计 76 美元，未加购。模型仍多看了两次图。页面没有显示订单总额，76 美元是按单价计算的。

色轮才检验自动补点。结构化查询未命中，动作 `b77eb1…` 留下未派发回执，340 × 340 局部图与模型收到的图片摘要一致。补点前后剩余时间从 58,986 降到 56,532 毫秒，只有一次网页点击。随后新动作按 `e2` 切换主题。末帧尚在过渡，配色属性变化和两次同页色号有回执支持。`normal` 本身不能证明浅色。旧组没有拿到同样的视觉工具参数，不能将差异全归因于驱动。

**工程验证。** 早期直连商店导航失败，窄视口又出现固定页眉、懒加载和弹层。新增原图稳定性检查与可见区域裁切。订阅弹层遮住中心时仍拒绝。首轮回归有两项失败，该轮 SDK 相关 133 项通过，7 条依赖警告。两个站点、三道题只能说明本次可行性。

### 追加试点，真实商城到预览，测试店到完成页

上一组表格使用 WorkSwarm 界面计时。从网页发送到最后一次服务端终答重新计算，挂件旧版 206.42 秒，新版首次 226.35 秒、复测 48.05 秒。复测少用的 158.37 秒有约 104 秒来自工具之间的等待。色轮新版 55.10 秒，旧版 486.24 秒后手动停止。两题均未动用系统桌面截图。

新一轮在 Adafruit 首页搜索徽章，读图对照详情、加购一次，普通结算页显示一件和 5.55 美元小计，运费仍未知。用时 64.52 秒。Met 挂件也进入访客邮箱页，未提交。购物题验证的是结构化操作中间穿插读图，画布题才验证同一次点击自动转视觉。

在单独的 SauceDemo 试验实例中，登录和核单各暂停一次。模型仍用 task_tool，宿主发回 review_required、阶段和原任务编号，界面显示本阶段确认卡。登录由测试程序代表操作者在原标签完成，登录后的目标可以换文档。核单时严格复读同一文档、商品和总额，先消费一次性许可再派发一次 Finish。同题的一次运行用时 73.53 秒，读到完成页。前几次曾发生阶段误报、模型连接错误、选款中断后丢失会话。此结果不代表生产稳定性或真实订单数量。默认不开启演示策略，不能把它用于真实商户下单。

选款后再加购的补充试验中，Chrome 两次确认收到了输入，购物车仍为空。宿主现在在派发前就锁定该次加购，拒绝第二次加购。提交前后必须读回页面，不能把浏览器回执当成订单结果。

## 六、风险与回滚

- **重复观察。** 浏览器 MCP 识别无变化的重复取图、读取和交替循环，回执给出 no_progress。当前仍有遮挡采样失准和动态页面使计数复位的风险。直接集成 Python 的宿主需要自行管理观察循环。
- **再扩大覆盖。** 在长商品列表、轮播、跨帧页面和真实多窗口重复同题。分别统计业务完成、误输入、重放、耗时和资源。取图失败不能推断页面不存在，旧组也具备视觉工具。现有样本不足以切换全局默认。
- **交易仍需单独验收。** 真实商城已经走到结算预览，登录接手和提交只在公开测试店验证。#7960 的验证码接手、自营和到货筛选、改地址、支付码停手及商户端订单数量仍需验证。宿主必须保存授权范围和待核对结果。跨委托重新打开的网页不得当成原会话继续写。
- **回滚按会话执行。** 先停止新任务进入试点，处理完已派发或结果未知的动作。新建会话可选 `backend="playwright"` 保留统一入口，或关闭 `COMPUTER_USE_WEB_PILOT` 后恢复旧执行者。切换前先交回未完成状态，禁止在另一个后端自动重放。

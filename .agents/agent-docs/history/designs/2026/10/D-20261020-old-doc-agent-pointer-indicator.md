---
topics: ["input-routing", "agent-integration"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-10/agent-pointer-indicator.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Agent 虚拟鼠标与操作目标标记

设计或调查。日期 2026-10-20 采用Git 提交日期。

状态：历史设计提案。日期：2026-10-08。

后续需求改为统一用鼠标表示元素操作和输入，并要求纯可视化、不影响执行流程。当前实现见虚拟鼠标；本文中的 AX 矩形标记、输入不显示鼠标、新增观察租约等设想未采用。

## 机制与选择

让用户看出 Agent 正在操作哪个窗口、哪个位置，同时保持原有输入行为、用户焦点和模型观察的含义。鼠标箭头表示工具派发鼠标事件的位置；通过无障碍执行的操作用目标标记表达，不能把两种路线画成同一种“真实鼠标点击”。

第一版采用 Swift 后端中的独立显示组件：复用执行时已经确认的窗口与坐标，绘制不激活应用、可穿透的透明浮层。显示异常只导致标记缺失，不能让输入失败、重试、改走前台或切换桌面模式。

## 验证及边界

先做一个可丢弃的原生窗口夹具，验证浮层机制，不接入业务应用特判。

必须确认透明穿透、不抢焦点、普通窗口排序、部分遮挡、双窗口切换、截图排除、命中校验和 reset 清理。人工观察短点击及原生动作是否可见，量测开启标记带来的额外开销。若某个视觉场景无法可靠显示，确定其隐藏条件后才进入主流程。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-10/agent-pointer-indicator.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `1387970a20497f53`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/archive/designs/2026-10/agent-pointer-indicator.zh-CN.md)

[同月目录](INDEX.md)

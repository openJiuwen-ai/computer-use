---
topics: ["input-routing", "window-observation", "architecture"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-060-expert-popup-live/element-click-route-design.zh-CN.md"]
---

# D13-060 分支菜单项的元素点击

设计或调查。日期 2026-11-08 采用来源文件或批次日期。

Worker01 使用 SDK b4bbcfaaea1b44cef26a9aa931011a15fb621351 和签名驱动 5fa79e15…，MCP 禁用全局输入。Wireshark 所属 PID 2378。以下证据均来自该实验。

打开 Apply as Filter 子菜单、独立 AX 和 WindowServer 样本 · 叶子 Selected 是子菜单 CG8217 的直接 AXChildren，也是原分支节点的 AXChildren。叶子的 AXParent 与该分支 CFEqual，叶子的 AXWindow、叶子的原生窗口桥接、分支的 AXWindow 均指向上一级菜单 CG8214。分支的 AXParent 是 CG8214 的 AX 对象。子菜单的 AXParent 是应用。点 (695,143) 上应用 AX、系统 AX 命中同一叶子，WindowServer 命中 CG8217。

## 验证及边界

同签名真实基线仍能复现原生零输入拒绝，另一路定向坐标成功。候选只发一次 Element.click()，提交本来的 AX 元素句柄，不事先用坐标点击目标来改变界面。必须确认证明材料对应当前同一分支和原生窗口、同一 PID 及相同左键事件接收者，完整保存 dispatch 和最终真实 1/7。截图可用于独立对照，元素点击的资格不能依赖模型先拿到像素图。

同名但不同分支且窗口退役的现有真实反例应继续零事件，另加同一活子菜单、逆向分支变更或原叶子被另一个对象替换的可控回归。后一种机制当前仅有设计反例，真实分支切换同时更换了窗口 ID。

原件涉及 同一元素的真实对照、错误假设及最小接缝。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-060-expert-popup-live/element-click-route-design.zh-CN.md`。 内容摘要 `88d1a684b2c138a1`。

[同月目录](INDEX.md)

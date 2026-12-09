---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-058/attempt-001/evidence/wireshark-filter-click-and-context-forensics.zh-CN.md"]
---

# D13-058 Wireshark 捕获过滤器的元素命中与同调用上下文

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原 DeepAgent 的 e3/e4/e5/e7 对应 MCP execution 4/5/6/8。SDK 726d8b4、签名驱动 2168d4a5、Wireshark 4.6.9、自有 PID 52000／CG 10366，native root 0／scope0，全局输入禁用。下文只讨论如何将文本送到过滤框。 执行版本与日志哈希 · 模型原始 journal · 原生归档 · 独立窗口身份

e3 ws.element(7).click() · Element 7 确实是原窗口的 t45／AXTextField／Capture filter entry。req45 的原身份、作用域、可用和几何均成立，AX 点命中却为 t36。req23 的真实双向关系显示 t36 是直接父级 AXComboBox（Capture filter selector），不是另一个独立窗口。几何是 root (50,50,1052,665)、父 (227,284,322,20)、子 (228,285,306,18)。原生命中路线以 insufficientEvidence 退出，唯一其他声明 AXRaise 虽就绪，却不是所请求的点击。

## 验证及边界

元素点击。 选择器和原生元素均正确。命中落到同一合成控件的父级是实际的元素路线能力缺口。在当前证据下，拒绝继续向该父级送点击是合理的。父级也有自己的控件语义，同窗、同属、矩形嵌套都不能单独证明点属于原输入区。现有 canQuerySystemHit 的直接父级细化仅证明了特定的按钮／Group 情形。此调用没有逐候选 element_pointer_hit 记录，因此 (381,294) 只是子矩形计算中心，不能冒充当时实际选中的点。成功的 (350,293) 在原文本框内，但它走的是单独的已交付坐标路线。 命中记录与路由条件 · 父级补充命中规则

省略窗口的文本输入。 e2 的 App 观察公开显示 Current window: unknown，即使原生目录报告某窗口有输入，也未给这次无参数调用发布无歧义的 App 接收上下文。e4 点击拥有独立的已交付图像点和确切窗口，能内部取得新的同窗焦点证据。其写后观察在同一脚本内已经采集，仍等待 MCP 最终合并和对外交付。keyboard_context() 在任何新 native 查询前从 instance.input_context 固定默认范围，MCP 只在 finish() 对最终保留的观察触发 observation_delivered。

原件涉及 两处边界、一组无全局输入复验。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-058/attempt-001/evidence/wireshark-filter-click-and-context-forensics.zh-CN.md`。 内容摘要 `74b9ba476f50bb50`。

[同月目录](INDEX.md)

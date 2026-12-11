---
topics: ["window-observation"]
sources: ["cua-docs:geo-a11y-compress/compact-notes-keypad-20261126.zh-CN.md"]
---

# [Windows] Windows 数字键布局与默认观察附注

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

2026-11-26，基于 ax-rendering-pipeline 的 a3f4eb8f 工作树，修复 Windows 审查中的第 1、4 项。验证分为同一批原生帧的新旧渲染对照，以及重新构建后在 Windows 桌面的实际 MCP 读取。原问题与单变量实验 · 去除窗口路径和内容后的计数

十个按钮的矩形足以还原键盘。原布局算法却把每条 UIA 阅读流查询一律作为排序证据。计算器逐个按钮报告“不支持”并返回空目标，导致按钮退出空间分组。

## 验证及边界

下表是公共渲染器交付的树文本行数，排除 MCP 窗口和采集状态头。稳定重读取连续两次真实采集且比较结果为 unchanged 的样本。

四组的 1 行均为 Tree: unchanged。在 Windows 实机上，资源管理器、WPF 和 WinForms 的稳定重读也都只返回 4 行 MCP 文本，包含窗口和采集状态，附注为零。向测试目录新增文件后，MCP 仍交付 53 行差分。资源管理器首次与第二次读取还有较大的正文差分；原生对象或属性发生变化时，正文如何压缩是另一项问题。

原件涉及 数字键布局、默认附注的内容、上限与差分、同帧结果。

原件 `cua-docs:geo-a11y-compress/compact-notes-keypad-20261126.zh-CN.md`。 内容摘要 `ead7fca985fce1e1`。

[同月目录](INDEX.md)

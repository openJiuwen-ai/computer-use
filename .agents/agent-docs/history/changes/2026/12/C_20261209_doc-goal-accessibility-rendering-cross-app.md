---
topics: ["window-observation"]
sources: ["cua-docs:goal-accessibility-rendering-cross-app.zh-CN.md"]
---

# goal-accessibility-rendering-cross-app.zh-CN

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

/goal 在 [本机路径] 的现有工作基础上，完成通用无障碍压缩渲染的设计、实现和真实验收。以腾讯会议「预定会议」表单为质量基准，让使用公开 SDK 的多模态 Agent 在广泛应用中，通常只需一次默认读取，就能理解界面主要内容、对象之间的关系、当前值与状态，并确定执行下一步所需的元素编号和动作。按界面选择合适的表达方式，覆盖表单、列表、表格、大纲、卡片、编辑器、多区域窗口与浮层。优先在 macOS 实机验收，通用算法放在共享渲染层。

先阅读工作树的 AGENTS.md，以及 ~/Codes/cua-docs/ 下的 accessibility-rendering-pipeline-current-20261123.zh-CN.md、accessibility-rendering-generalization-audit-20261123.zh-CN.md、accessibility-rendering-cross-app-strategy-20261123.zh-CN.md。保留并检查工作树已有修改。已有方案和样本用于起步，可根据新证据重做影响泛化的流程。整个目标以跨应用交付效果为准。

原件 `cua-docs:goal-accessibility-rendering-cross-app.zh-CN.md`。 内容摘要 `78c76988e8bf1e3a`。

[同月目录](INDEX.md)

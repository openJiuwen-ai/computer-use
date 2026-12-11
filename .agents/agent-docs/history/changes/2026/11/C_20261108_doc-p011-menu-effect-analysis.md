---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D02-005/attempt-001/control/p011-menu-effect-analysis.zh-CN.md"]
---

# R200-P011 · 菜单效果与原生动作异常

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D02-005 使用 5c30f27bd672001394258b6015c1d9cb61e95207。原生行号对应 guest MCP 归档 中的 JSONL。模型结果及截图见 独立核验。

原 Window 0，原生行 163 · 目标 t166 持有精确 AXURL 且处于选中状态。经 t161 cell、t136 row 到 t26 outline。outline 的完整 AXChildren 没有 AXMenu。该读取早于派发数秒

## 验证及边界

独立工作树分支 codex/p011-menu-observation-20261108，基线 2f0fe9c，候选 37deb74。沿用完整原生输入事实中的 AXShowMenu invoked 和对应的精确 Binding。只比较已有原窗口 AX 快照，并对实际交付的该次观察提示菜单元素的窗口作用域。保留原始异常和 opener 未确认。

基线新增回归失败，正例缺少原 Window 引导。相邻的动作未调用、原生目标不同、关系不完整、其他表面和菜单早已存在均不提示。

原件涉及 证据门槛和落点、负例和重放、候选实现验证。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D02-005/attempt-001/control/p011-menu-effect-analysis.zh-CN.md`。 内容摘要 `55464ad600796d74`。

[同月目录](INDEX.md)

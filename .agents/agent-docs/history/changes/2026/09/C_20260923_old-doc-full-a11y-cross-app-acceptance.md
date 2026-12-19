---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/full-a11y-cross-app-acceptance.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# Full A11y 跨应用展示验收

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-23。被测版本：7d5a77b；对照版本：c084f30。结论：信息保留检查通过，简洁性部分通过；访达和 VS Code 出现体积回退，需要继续优化通用规则。

## 验证及边界

应用 · 字符数（旧 → 新） · 变化 · 展示节点（旧 → 新） · 最大缩进深度（旧 → 新）

计算器 · 1,928 → 1,517 · −21.3% · 40 → 40 · 4 → 4

原件涉及 方法与范围、已通过的观察检查、继续探查检查、未通过之处及原因、1. 空值把透明布局变成了必须保留的节点、2. 通用动作使大量包装和重复文字无法折叠。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/full-a11y-cross-app-acceptance.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `a81586bee1f05684`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-09/read/full-a11y-cross-app-acceptance.zh-CN.md)

[同月目录](INDEX.md)

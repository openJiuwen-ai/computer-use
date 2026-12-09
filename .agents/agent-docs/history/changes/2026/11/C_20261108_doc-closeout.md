---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-006-menu-preparation-effect-live/worker01-live-003/closeout.zh-CN.md"]
---

# D13-006 菜单请求实机对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一 Worker01 自有 VS Code 1.143.1，PID 48714、CG 10262、内核出生 1794175064.397364。基线 515904f 与候选 4f842eb 使用同一签名原生驱动 2168d4a5，均关闭全局输入。各自通过真实公有 MCP 读取 Terminal 菜单，用本会话的唯一 New Terminal 元素请求一次点击。两个会话各自的原生请求编号均为 50。 结构化对照

实际机制 · AXPress 打开父菜单，AXCancel 清理，均返回 0 · 相同

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-006-menu-preparation-effect-live/worker01-live-003/closeout.zh-CN.md`。 内容摘要 `19ddce11386ceeb1`。

[同月目录](INDEX.md)

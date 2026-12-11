---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-057/attempt-002/evidence/typing-route-audit.zh-CN.md"]
---

# D01-057 · Chrome WebUI 输入路线核查

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本次源码 94c66aeb68b47e956a6e0418a76902b3f2a219a3，签名驱动 SHA-256 e3bc9c43b532cc7ffd07c70720f4c92b6451904223452de93d5589b1bf4db221。Chrome 156.0.8078.80。原窗口 CG 2675，PID 33219，公开 Window 0／Element 215，原生目标 1pziq7if9ccb:t225。

Exec 4，type_text(..., replace=True) · 请求 51／行 1577 的键盘候选已为 supported=no，焦点尚在其他节点。请求 63／行 1627 只成功设置 AXFocused，回执行 1629 为 notDispatched。请求 64／行 1634 证明原目标已聚焦、选区已知、前台及键盘 surface 都是原窗口，同一键盘候选仍不支持。 · 宿主行 350。字段仍为空。回执分列 Effect: possible、input=notDispatched 和 native element focus。

原件涉及 先确认拒绝原因、最小隔离实机对照。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-057/attempt-002/evidence/typing-route-audit.zh-CN.md`。 内容摘要 `4f353561fd15635c`。

[同月目录](INDEX.md)

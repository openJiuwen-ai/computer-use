---
topics: ["window-observation", "verification"]
sources: ["cua-docs:evidence/ax-rendering-exploration-20261117/stable-numbering-diff-probe.zh-CN.md"]
---

# 跨帧编号、条目归属与状态差分的小样本对照

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

2026-11-17 离线重放。原生输入来自私有历史记录中的飞书窗口 143 与 App Store 95、107。使用原位加载的 Rust 扩展，SHA-256 为 60824a9a7fbd7395dbb13d7a62fe08a293feac95ee09e2cfe2ea01e4c3510ee3。位置、动作状态与父级的变体都是对同一历史捕获的合成扰动。没有实际 UI 操作或模型请求。

已知条目根编号为 64、82、97。原型用这些编号作为跨帧键，要求捕获中的父级与倒推子关系一致。只有几何和归属同时成立的文本才编入该条目的一行。原型允许位置证据不明确的原有对象单列，完整保留编号。

原件涉及 App Store、私有产物。

原件 `cua-docs:evidence/ax-rendering-exploration-20261117/stable-numbering-diff-probe.zh-CN.md`。 内容摘要 `a2bb9b3105fc119f`。

[同月目录](INDEX.md)

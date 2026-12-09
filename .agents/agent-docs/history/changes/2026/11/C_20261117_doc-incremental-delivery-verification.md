---
topics: ["verification"]
sources: ["cua-docs:evidence/ax-rendering-layout-20261117/incremental-delivery-verification.zh-CN.md"]
---

# 布局与动作目录差分验收

研发或验收记录。日期 2026-11-17 采用来源文件或批次日期。

本次修改基于 10c91a8d9c4313535a0e72f3b8f2ea7ef9775ac6 的工作树，合并回放时包含同期的紧凑渲染改动。用于以下回放的 macOS 调试扩展 SHA-256 为 ab873c7646ab784d7d79b30a38b44a518f5861587551512acebe073dbee58e88。回放经 Python SDK 的 DisplayDocument、Rust 基线持久化与差分交付，无需桌面操作。

布局顺序随每个有效原生父范围独立保存。差分仅交付当前帧捕获范围内移出、插入或挪动的真实编号。通过最长递增子序列留住相对顺序未变的锚点。编号从这次捕获的布局中移出时，说明布局变化，元素身份及数据覆盖仍分别判断。

原件涉及 记录入口和原生可见行。

原件 `cua-docs:evidence/ax-rendering-layout-20261117/incremental-delivery-verification.zh-CN.md`。 内容摘要 `17056d7afea1f126`。

[同月目录](INDEX.md)

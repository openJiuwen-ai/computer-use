---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-058/attempt-001/control/chrome-operator.zh-CN.md"]
---

# D01-058 · Secure DNS 的关闭和恢复

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原提示 SHA-256 ffb1c6ac996b3d9147a97bc2b913c12db494bcd6e34fc815073184cb69c349e7，原定义 SHA-256 64ac38cc2cce0abc14268ee3749fb49b7998dbf592621cf51d00a6e7be876569。没有声明文件素材，初态要求本次独立 Chrome 开启 Use secure DNS 并记录提供方。

Worker01 已明确独占交接后，记录现有 Chrome PID、启动时间和原生窗口集合。用独立的整个 user-data-dir，不能在原 Chrome 数据目录仅新建一个普通子 profile。实际 Chromium 桌面 Secure DNS 读取浏览器实例的 Local State。 Chromium 设置实现

原件涉及 最短实际准备、判定和收尾。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-058/attempt-001/control/chrome-operator.zh-CN.md`。 内容摘要 `6126d41ad78ce277`。

[同月目录](INDEX.md)

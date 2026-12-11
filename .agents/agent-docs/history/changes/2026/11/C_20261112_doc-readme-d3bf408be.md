---
topics: ["window-observation", "performance"]
sources: ["cua-docs:evidence/sdk-rust-read-only-20261112/README.zh-CN.md"]
---

# [macOS] performance 分支 macOS 无障碍读取迁移

研发或验收记录。日期 2026-11-12 采用来源文件或批次日期。

源码提交 ff73916b611296f6a5148f79d189405abcbaead2，树 e81cedbde81db92e055eaab72370834162b9e30c，从 develop 的 e6b3e161 分出。仅为 macOS 已标记的 AX 节点查询调用 Rust。Swift 驱动、Agent、截图采集与交付路径均与 develop 一致。MCP 内部沿用原诊断帧发送 Rust 编码的 AX 日志，并让增量基线在落盘恢复后仍持有 Rust 比较结构。Python 保留公开接口、会话、读取编排和写入选路。 实施方案 · 逐样本数据

224 项 Python 单测、7 项子测试及 162 项 Rust 单测通过。SDK 与 MCP 分别核对 50 条合成请求和 79 条真实飞书回包的 JSONL 请求序列与公开结果。探针确认显式窗口、菜单和写后观察使用 Rust 快照。固定 942 节点回包的 SDK P50 为 2,727 → 501 ms，MCP 交付 P50 为 3,403 → 877 ms。每版各四次。 JSONL 回放证据

原件 `cua-docs:evidence/sdk-rust-read-only-20261112/README.zh-CN.md`。 内容摘要 `4d368f504fd0f923`。

[同月目录](INDEX.md)

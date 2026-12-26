---
topics: ["performance"]
sources: ["cua-docs:evidence/sdk-rust-write-perf-20261111/3575e091/README.zh-CN.md"]
---

# 固定小写入延迟对照

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

冻结树 670551a2… 与 3575e091…。SDK 每臂 16 个有测量的独立会话，MCP 每臂 12 个，交替执行。每次会话核对全部 47 条预期请求和公开结果。无桌面采集和实际输入。单位 ms，每格为 P50 / P90 / P95。

SDK 写入 · 5.57 / 5.85 / 5.96 · 7.95 / 8.24 / 8.29

原件 `cua-docs:evidence/sdk-rust-write-perf-20261111/3575e091/README.zh-CN.md`。 内容摘要 `3e2dfc1c3376dd61`。

[同月目录](INDEX.md)

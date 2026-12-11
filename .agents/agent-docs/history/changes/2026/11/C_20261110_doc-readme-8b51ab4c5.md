---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-contract5-20261110/272d3078/README.zh-CN.md"]
---

# SDK 合并候选 272d3078

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

固定源码树 272d3078825b4cc7d353148dba7b3ab470292a92，ARM64 CPython 3.11 release 扩展 SHA-256 158d808acdbb301563100b097b9719a6055580a510e7a273f4014aaaa7f3fc26。在 c22e9078 的请求、事件和固定窗口迁移上接通通用 Select 分支派发。隔离切片在冻结版复验 21 种分支场景及跨等待的键／控制对象存活。其单次分发微测增加 0.015–0.115 µs，暂无端到端归因。 前一合并候选 · Select 证据

全量 Python 3,057 项、160 子测试通过，3 跳过。Rust 194 项通过。SDK 和原样 MCP 各匹配 47 条严格请求，四个反例被识别。飞书各匹配 79 条请求、14 个 CUD2，MCP 另匹配 99 条稳定诊断。 Python · Rust · 严格回放 · 飞书 SDK · 飞书 MCP

原件 `cua-docs:evidence/sdk-rust-contract5-20261110/272d3078/README.zh-CN.md`。 内容摘要 `e6935c05b7a2bd7d`。

[同月目录](INDEX.md)

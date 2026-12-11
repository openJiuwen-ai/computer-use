---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/builder-ownership/README.zh-CN.md"]
---

# 移交已组装的原生节点字段

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

归一化的 Builder::build 已持有完整节点数据。原实现先按固定顺序深复制字段组，然后再按节点白名单深复制整个输出节点。改为按相同白名单顺序查找首个键，移交已有的键和值。未知字段仍省略，重复键仍取首项，空值和嵌套顺序保持原样。唯一调用点在原有字段、关系和深度校验之后，后续只读取独立的节点元数据。

独立 A/B 使用 macOS arm64、CPython 3.11.16、Rust 1.85.1、PyO3 0.30.1 release。A 为树 7c65505efb32b89b31d314d25da8df3c0980b654，B 为树 27cb9aae55fb0fed61b94435f29ca68e14760f3f。候选只改动一个 Rust 事实文件，驱动、MCP 和 Agent 源码与冻结行为基线 670551a2f8d2799bdefa641d114563fd3ac493c3 一致。独立证据确认后，移动逻辑和最小排序回归已落入当前工作树，交由主线集成验收。

原件涉及 直接分配计数、等价性。

原件 `cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/builder-ownership/README.zh-CN.md`。 内容摘要 `82e304e0c679d2ac`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "verification", "performance"]
sources: ["cua-docs:read-performance-rust-20261110.zh-CN.md"]
---

# [macOS] macOS 读取 Rust 迁移与性能验证

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

工作树为 ~/.codex/worktrees/efficiency-rust/computer-use，分支为 efficiency-rust。A/B 基线固定在 57c2e3b808d3f618ac5ec548abbcb76a4c8203a4，是这次迁移前的读性能分支。基线已包含此前实现的 CUD2 和可选 Rust 扩展。

Swift 驱动 · AX 调用和采集顺序沿用原流程。空值、布尔、常规字符串、点和尺寸以类型化记录贯穿采集、发布和编码。输出仍使用原协议。

## 验证及边界

582 和 942 节点的两份冻结快照核对了正文、元素详情、引用、字段类型与别名及检查点，未发现差异。事实索引可达的 GC 跟踪对象仍为 78,588 和 125,691 个。该对象计数反映索引内部的表示规模，不能替代整链 GC 暂停测量。 快照对照

默认 CUD2 和普通诊断回调分别运行同一混合工具链，12 次完整 MCP 返回、78 条原生请求和 19,819 条稳定管线事件一致。完整回包仅对照归一化本次日志路径和耗时，稳定事件的另行对照使用固定的易变字段清单。混合链含显式读、写、再读和写后不变 diff。 默认协议 · 普通诊断

原件涉及 实现范围、回放验证、实机性能。

原件 `cua-docs:read-performance-rust-20261110.zh-CN.md`。 内容摘要 `1ea039f7db6ca22d`。

[同月目录](INDEX.md)

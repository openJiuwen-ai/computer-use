---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-pipeline-runtime-20261111/README.zh-CN.md"]
---

# 通用节点生命周期与顺序执行迁移

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

272d3078… 是上一合并候选。隔离节点／顺序初版为 ecdb7576…，将顺序推进交给 Rust AsyncFlow。迭代版 09af43f4… 使用专用 Rust cursor，Python 仅等待每个已选择的 effect。同步节点在 Rust 选择默认控制、发出 enter、调用现有处理器，并在异常或返回后通知同一控制。异步节点沿用 Python 的 await 和已捕获异常范围，阶段通知由 Rust 执行。异步顺序保留当前任务、上一个步骤的生命周期、原迭代器顺序、等待后的值和首个失败或取消的停止语义。

两个最小对照先在冻结版确定期望。一个验证诊断回调中的 sys.exception()、替换异常的上下文和外层异常恢复，另一个用真实 Task.cancel 检查当前步骤在清理时仍存活，并在原任务发出结束事件。两份隔离版各通过 130 项、23 子测试，初版另通过 SDK/MCP 各 47 条严格回放和四个反例。

原件 `cua-docs:evidence/sdk-rust-pipeline-runtime-20261111/README.zh-CN.md`。 内容摘要 `4aabd540db996f8d`。

[同月目录](INDEX.md)

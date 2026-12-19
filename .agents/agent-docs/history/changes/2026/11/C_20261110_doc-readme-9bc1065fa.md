---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-terminal-diagnostics-20261110/admission/README.zh-CN.md"]
---

# stdout 回包校验与终结诊断的原任务顺序

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 SDK 在同一个 stdout 任务轮次完成协议回包校验、command_end 和 command_diagnostic_end。已有 Rust 迁移先合并了两条终结诊断，回包校验仍通过独立的宿主调度执行。新回归在真实协议子进程返回目录时，从校验阶段调用 call_soon，证明上一候选会在诊断前运行新任务。冻结版匹配原顺序，上一候选失败。

Rust 连接在完整帧就绪时交出一次回包事件。宿主在原 stdout 任务内校验并按原顺序记录两条诊断。派发和清理仍由 Rust 持有，校验拒绝及取消时保留原失败原因。计时诊断继续分开记录协议解码和实际诊断时间。带代理项的普通 JSONL 保留原回包、异常和诊断。无回包校验回调的私有调用保留独立诊断失败后的原返回值。

原件 `cua-docs:evidence/sdk-rust-terminal-diagnostics-20261110/admission/README.zh-CN.md`。 内容摘要 `9a26d0da1e693638`。

[同月目录](INDEX.md)

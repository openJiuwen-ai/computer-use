---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-terminal-diagnostics-20261110/README.zh-CN.md"]
---

# 命令终结诊断交付与配对计时

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 SDK 670551a2… 的 stdout 接收任务在同一轮同步发出命令结果和计时诊断。先前 Rust 候选分别派发两个 host 消息。第一条诊断回调使用 call_soon 提交的工作可以插到两条诊断中间。回归将这一点固定在正常结果和驱动报告错误两个场景，并保留诊断回调自身抛错的行为。冻结版两项均通过，前一 Rust 候选两项均失败。

ea55d371… 将真实回包的终结诊断和计时数据交给同一个 stdout 宿主回调。第一条完成后计算实际诊断时间并发出第二条；保留各自的数据、字段顺序和原有错误处理。连接异常仍按原路径单独交付。可在回调内观察到两条记录之间无宿主调度让步。

原件 `cua-docs:evidence/sdk-rust-terminal-diagnostics-20261110/README.zh-CN.md`。 内容摘要 `498d1b2dd9a40fcd`。

[同月目录](INDEX.md)

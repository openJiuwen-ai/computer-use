---
topics: ["window-observation", "verification"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-write-partial-evaluation.md"]
---

# L03 补充：部分树的 ID 写入与写后观察同条件对照

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

两版的三次 nodes 回应均为 265 个节点、128 个不同控件名称、14,389 个属性；具体名称集合、属性字段计数、属性状态分布完全一致。差异检查没有只比较节点总数。

阶段 · B0 / 候选 nodes 命令 ID · 原始日志行号（两版一致） · 采集结果

## 验证及边界

late-target-fixture/evaluate_large_write.py 只离线读取日志和证据，不导入 SDK、不启动进程、不操作 UI。它写入两轮各自的 partial-contract-evaluation.json 以及 large-write-partial-comparison.json，不会覆盖原 report。两轮修订评估的全部谓词通过：

四次工具均成功，三个阶段各有一次原生采集。

原件涉及 原失败与修订范围、原始证据、时延与结论边界、可复核的独立评估。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-write-partial-evaluation.md`。 内容摘要 `7cd7f63ed6ced978`。

[同月目录](INDEX.md)

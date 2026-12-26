---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-final-comparison.md"]
---

# 大树最终三版本对照

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

2026-11-07。三组仅使用完成且 passed 的测量：B0 large-tree-baseline-natural、详情生命周期修正前 large-tree-candidate-unlocked（下称 pre-details）、最终 large-tree-candidate-final。之前锁屏的 candidate-natural 不纳入。此前两版的 报告 和数据保持原样，本报告追加最终版本。

三组各 19 次工具、零工具错误、reset_ok=true，运行内源码与驱动均未变化。本次汇总只读既有小报告和 trace，没有 CPU 探针、驱动启动、产品修改或 UI 操作。

原件涉及 时延：名称收益保持，完整大树读取仍为秒级、字段、派发与输出保持、资源终点：额外展示图回收已消除，RSS 未下降、原生与 SDK 分段、最终版本身份与复现文件。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-final-comparison.md`。 内容摘要 `48db39d6eab7b368`。

[同月目录](INDEX.md)

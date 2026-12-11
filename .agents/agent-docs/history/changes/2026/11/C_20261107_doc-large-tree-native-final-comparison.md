---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-native-final-comparison.md"]
---

# 大树鲜读最终版本原生对照

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

有效最终版本为 large-tree-candidate-final，包含 captured-detail 复用后的代码；report 为 passed，source_unchanged、driver_unchanged 和 actual_ax_name_count_ok 均为 true，finalization_errors 为空。本次保留 B0 和 pre-details 的既有报告，另写本文件及同名 JSON。受锁屏影响的 large-tree-candidate-natural 仍不纳入对照。

各组五次 03-fresh-read-*，独立列中位数，单位 ms。原生与 command 阶段存在包含关系，不可相加。

## 验证及边界

最终 manifest：[本机路径]，SHA-256 为 1029bc0200d393283d541a4a42a9c6d6a22f27a1b873a7d625938ce64ef36feb。最终驱动 SHA-256 为 60176a1bba94bf710d7013d44666c33ef06438e928c751b2388d5183aa0109cd，与 pre-details 解锁候选完全相同。B0 二进制 SHA 不同，但前述 305 项原生源码哈希无差异；不将不同二进制写成完全一致的运行物。

计时定义沿用 large-tree-native-breakdown.md：native 总计包含最终 JSON 编码、ledger 与 stdout 写出；command 还包含请求、接收和校验等；readCatalogue／readAttributes 属于 collector 内部。backend_diagnostic 的日志时间是 Python 消费 stderr 的时刻，不能用来延长原生计时。

原件涉及 三版本耗时、采集完整性与查询参数、版本与计时边界。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-native-final-comparison.md`。 内容摘要 `1d7237ecf684c6d2`。

[同月目录](INDEX.md)

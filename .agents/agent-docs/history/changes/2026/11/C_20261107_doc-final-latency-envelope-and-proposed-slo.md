---
topics: ["architecture", "performance"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/final-latency-envelope-and-proposed-slo.zh-CN.md"]
---

# 实测分层时延与待确认指标

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

本记录完成阶段 5 的指标建议，没有宣布任何 P95／P99 已达标，也没有修改 SDK timeout、等待、重试或路线。指标是未来测量和验收的统计目标，不是运行时截止时间。当前样本不足以证明物理下限或整个 SDK 的 GA 时延。

已有正向结果的热名称解析，公开 SDK 方法 · 最终大树路径的后 9 次为 0.19–0.35 ms；同批 ID 方法平均 0.177 ms。只测固定观察／范围，不含工具启动 · 可提出 SDK 方法 P95 ≤5 ms 的初始目标，限定缓存命中、没有失效或补查；现有 9 次不构成 P95 通过证据。单独测一调用一工具的 MCP 开销，不能把此方法指标充作完整工具指标

## 验证及边界

最终大树三版本对照：鲜读、名称／ID／fresh、字段和资源终点。

最终腾讯会议配对链：方法／工具边界、路线、查询计数与前台。

原件涉及 当前数据与建议分开、与完整任务效果一起验收、证据与限制。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/final-latency-envelope-and-proposed-slo.zh-CN.md`。 内容摘要 `6a674b4f5fd75e7f`。

[同月目录](INDEX.md)

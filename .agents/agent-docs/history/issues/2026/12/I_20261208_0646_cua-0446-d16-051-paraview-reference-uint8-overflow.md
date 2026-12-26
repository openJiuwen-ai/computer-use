---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0446/issue.md"]
---

# [macOS] ParaView 参考表达式在 uint8 上计算平方发生溢出

原问题号 `CUA-0446`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D16-051。

## 现象与触发条件

对数据集提供的原始 uint8 体素按参考表达式计算 Squared，要求输出全部正确的平方值。

原参考步骤上的两个独立值在 uint8 运算中均溢出为 144。通过先转 uint32 保留真实平方值，VTI 的 16,384 个体素独立读回一致。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a58837b212b5a6be38f52d3fd283cedd2d6354e08a473195596242744825e096，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。参考计算未先提升数据类型，问题位于基准步骤。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0446/issue.md`。

[同月目录](INDEX.md)

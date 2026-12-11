---
topics: ["performance"]
sources: ["cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/cud2-open-profile/README.zh-CN.md"]
---

# CUD2 打开帧的耗时和单字段对象容量

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

在 01:20:55–01:20:58 CST 连续执行两种帧各 18 次。边界计时的中位数与 p90 如下，单位 ms，取线程 CPU。恢复合计已经包含包头和池读取、扫描与字节写入及尾部追加。独立阶段的分位数不直接相加。

打开帧并释放原始图 · 103.28 / 108.52 · 0.895 / 0.980

原件涉及 原始阶段拆分、单字段对象的容量实验、配对时延。

原件 `cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/cud2-open-profile/README.zh-CN.md`。 内容摘要 `8e31cb9f2911c2f0`。

[同月目录](INDEX.md)

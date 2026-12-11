---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/route-execution/port-oracle/README.md"]
---

# 写入选路与执行范围的冻结基线回放

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python SDK 源码树为 670551a2f8d2799bdefa641d114563fd3ac493c3。候选来自 route-execution.y8SgnOJh/source，运行于 macOS arm64、CPython 3.11.16。扩展和相关源码的哈希见 candidate-files.sha256。

93 个场景和 2,574 条有序事件逐字节一致。测试进入真实 SDK 的选路与执行管线，使用替身原生端口记录全部查询外效果。对照覆盖选择历史的单次快照、快照后的实时状态变化、最后失败路线的原因链及效果、八种执行家族、命令与回执身份、准备额度、原生回执及清理状态、超时、即时及异步错误和原任务取消。管线及点击诊断保留名称、阶段、分支、顺序与字段。只剔除墙钟时间戳，未剔除诊断条目。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/route-execution/port-oracle/README.md`。 内容摘要 `ba65624c2fd16253`。

[同月目录](INDEX.md)

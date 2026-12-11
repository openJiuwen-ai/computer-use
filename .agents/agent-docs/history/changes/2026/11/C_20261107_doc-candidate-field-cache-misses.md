---
topics: ["window-observation", "performance"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase1/candidate-field-cache-misses.md"]
---

# 候选真实链中前三个名称查询为何仍现场读取

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

结论：当前证据显示是原查询范围内必要匹配事实不足导致的合法缓存 miss，不是表单字段丢失、名称 matcher 错误或把 observation 整体 partial 当成总门槛。保持当前冻结产品，没有修改代码。

候选日志：../candidate-live/mcp-logs/2026-11-07T06-11-19-427Z-c9a8fd54-1525-4704-b452-7e2a7821044e.jsonl。离线逐来源 matcher 回放结果：candidate-field-source-matching.json。

## 机制与选择

当前没有把菜单栏从原搜索范围剔除、把 partial children 当空数组、跳过附属窗口或修改 FindFacts；这些做法不能作为本轮纯工程优化。也不能只因为表单有一个匹配就忽略其他原查询范围中的未知重复项。

现有实现是在所有原 scope 能共同给出唯一正结果时复用，否则走完整原现场查询。因此某一个 scope 的局部缓存缺口会使这次名称查询仍包含其他原 scope 的现场采集。这限制了该类初始表单步骤的性能收益，但当前真实链没有因此减少原本的搜索范围或改变成功效果。若未来进一步优化，必须单独论证多来源事实复用/缺口补读的合同与相邻场景，不能在本轮冻结后为追求命中率临时放宽覆盖。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase1/candidate-field-cache-misses.md`。 内容摘要 `d58b834b19f8cf4b`。

[同月目录](INDEX.md)

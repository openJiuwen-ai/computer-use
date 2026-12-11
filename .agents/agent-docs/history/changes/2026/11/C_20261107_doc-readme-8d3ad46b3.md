---
topics: ["window-observation"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase1-capsule-cost/README.md"]
---

# 最近观察胶囊的首次读取成本

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

准确接入点是 ConnectionPort.nodes()，在 decode_driver_reply 和原有 hints／input_containers 处理之后，为每份 DriverReadMetadata 无条件调用 capture_lookup_facts(facts)。它不是只在首次名称查询发生时构造，也不是只在最终语义发布时构造。query_nodes() 自身没有这段新增构造。

CapturedLookupFacts 对名称／path 所需字段作筛选，但为每个节点构造只读字典包装，并复制所有已取得关系；同时建立 node_sources／edge_sources。真正懒执行的是 ObservedLookupScope.resolve() 中的匹配和成功结果 memo。captured_lookup_scopes() 之后才筛选树是否属于显示来源，届时胶囊已经构造完成。

## 验证及边界

lookup_capsule_probe.py：实际函数的 10 轮计时、容器统计及独立 tracemalloc。

lookup-capsule-results.json：源码绝对路径与 SHA-256、Python／OS、原始样本、GC 和内存结果。

原件涉及 源码事实、10 轮构造及释放测量、独立内存探针、对首次 read 和 no-name 场景的判断、证据与复现。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase1-capsule-cost/README.md`。 内容摘要 `d5b095dc73001d5e`。

[同月目录](INDEX.md)

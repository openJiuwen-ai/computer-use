---
topics: ["documentation"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase2-derived-index-decision.md"]
---

# 展示节点与关系索引复用评估

设计或调查。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。阶段 2 候选：由 CapturedSnapshot 拥有 presentation_nodes 和 RelationPresentation，使只读 materialize 的准备与渲染阶段复用同一份索引。

_MaterializedSnapshot.presentation_nodes 仅将该次冻结 facts 的节点整理为 node→record；RelationPresentation 根据同一 facts／refs 形成 aliases 和关系分组，并验证原身份一致性。render 只读这些索引，每次输出的 groups／sources 是局部新建数据。准备和最终渲染的只读 materialize 共享同一 facts／refs，但拥有独立可变 roots，因而索引构造存在两次同输入重复。

## 机制与选择

本轮不采用该候选。重复构造存在，但目前不是值得扩大所有权与生命周期管理的热点。没有修改 preparation.py，也没有为未采用候选加入产品测试或生产缓存。

继续保留两个阶段的原独立索引及错误时点。若未来实测显示更大树或更多同捕获消费者使这一成本显著增长，再按相同边界评估；不据此改变算法、延后验证、共享可变 roots 或减少必要构造。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase2-derived-index-decision.md`。 内容摘要 `ce43bf74455b6f66`。

[同月目录](INDEX.md)

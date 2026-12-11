---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-bd75985/continuation.zh-CN.md"]
---

# D01-058 显露后的精确点击约束

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 bd7598537dd7198418e8c11b07274214c13a0561 基于已实机验证的 V2 dcf3fad。V2 在一次真实调用中接受了变化的裁剪命中，执行一次原开关显露并定向点中同一叶节点。后续独立观察和自有 Chrome Local State 确认 Off，证据中 samePassiveHit=false，原有 Chrome 保持原样。V2 实机报告

本候选处理另一个源码路径。显露已经确认、首次精确派发前因新状态拒绝时，原 Gate 可按同一路线族刷新。旧普通候选由路线族相同进入刷新，可能带来粗粒度命中、滚轮或窗口准备。修订后，只有已在原生边界进入显露动作的同次操作，以及操作开始前锁定的原目标和范围，会延续精确命中要求。再次选路只提供已就绪的原叶节点定向点击，执行层再次确认此合同并跳过准备。普通点击、同次操作的其他读取目标和后续新调用维持原语义。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-bd75985/continuation.zh-CN.md`。 内容摘要 `e59afe997b339a7d`。

[同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase2-json/README.md"]
---

# JSON 序列化生命周期优化证据

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。基线为 68b58dc 的 computer_use_engine/json.py，候选位于 6c03/computer-use 工作树。对应设计阶段 2、矩阵 D02、D03、D05。

原 dumps 在每次调用内定义递归 encode。函数通过闭包引用自己，同时持有该次遍历的 active 集合，形成无法仅靠引用计数释放的环。成功和循环输入异常两条路径均可复现。

## 机制与选择

普通成功序列化中的闭包并不直接捕获整棵输入；本次不将该问题描述为永久泄漏或每次保留整个观察图。已确认的问题是每次调用产生额外的不可达循环垃圾，需等待循环 GC。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase2-json/README.md`。 内容摘要 `75ccda18ffc04296`。

[同月目录](INDEX.md)

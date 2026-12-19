---
topics: ["performance"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/separate-details-lifecycle/source-audit.zh-CN.md"]
---

# separate_details 延迟释放：有限源码审计

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

新增 memo 为 DisplayTree → tuple[PreparedNode]。replace(node, depth=...) 只生成浅层包装，与原 prepared.nodes 共享冻结字段；这些字段在 DisplayTree 构造前即存在，遍历与 memo 都没有写入回指树或 memo 的字段。此处没有发现形成渲染环的新回边。memo 会增加 DisplayTree 存活期间的包装持有量，既有专项测试已证明树／prepared／节点可分别释放；不能据此忽略当前真实链暴露出的既有渲染环。

## 机制与选择

产品仅修改 rendering/document/details.py 的原返回表达式外围，添加 try/finally 清空 visit。正式测试落在 tests/unit_tests/test_separate_details_lifetimes.py，与准备版本内容完全相同。

regression-before.txt：未修复候选上 4 failed、1 passed；regression-after.txt：新测试 5 项、前述递归生命周期 12 项、memo 5 项共 22 passed。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/separate-details-lifecycle/source-audit.zh-CN.md`。 内容摘要 `981677a0cb4ecfc6`。

[同月目录](INDEX.md)

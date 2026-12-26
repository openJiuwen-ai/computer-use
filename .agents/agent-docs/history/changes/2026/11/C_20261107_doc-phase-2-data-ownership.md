---
topics: ["window-observation"]
sources: ["cua-docs:engineering-latency-optimization-20261107/phase-2-data-ownership.zh-CN.md"]
---

# 阶段 2 观察数据所有权与重复处理优化

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

先处理 dumps. .encode、展示树的局部递归函数等已证实的循环。优先把递归函数移为模块级 helper，显式传入原有上下文，使调用结束后上下文能够释放。保持原递归顺序、对象访问次数的语义、循环检测、错误类型和原取消检查职责。

不得顺便更换遍历策略、改变深度边界、把短路逻辑变为全量遍历，或改变数值与字符串格式。若仅搬函数不足以解决问题，先报告残留成本；新的遍历算法不属于本轮。

## 验证及边界

以 DecodedDriverObservation 为请求内权威，复用已经生成的 query facts 和按需语义 reply。每份新响应仍走原验证；不能以 session 相同、节点编号相同或 schema 相同跳过数据验证。

列清 DriverWire、查询事实与语义适配器间当前必须分开的解释。相对 URL 的语义展开、读取状态、原始选择器及补读路由仍完整保留。一个消费者不需要语义 reply，可以继续只用 query facts；不能为了统一表示，强迫每次查询创建整份展示图。

原件涉及 进入条件与交付范围、必须保持的合同、源码落点与已有成果、实施任务、2.1 建立分配与消费者清单、2.2 去除已经定位的闭包自引用。

原件 `cua-docs:engineering-latency-optimization-20261107/phase-2-data-ownership.zh-CN.md`。 内容摘要 `24d94fc90debcad4`。

[同月目录](INDEX.md)

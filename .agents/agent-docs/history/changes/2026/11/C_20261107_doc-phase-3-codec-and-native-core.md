---
topics: ["project-evolution"]
sources: ["cua-docs:engineering-latency-optimization-20261107/phase-3-codec-and-native-core.zh-CN.md"]
---

# 阶段 3 编解码与局部原生数据内核

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

本阶段研究必要数据处理仍然较慢时，如何通过兼容编码库、类型化表示或局部原生实现降低工程成本。不改变匹配、遍历、规范化、diff、摘要或执行算法，不迁移系统后端选路与判断。 阶段有三个顺序决策点；完成研究后结论可以是继续使用 Python，不要求为了完成阶段而引入 Rust。

遵守总设计、阶段 0 基线与验收矩阵。先完成阶段 2 数据所有权的相关改动，再以剩余热点决定本阶段产品范围。

## 机制与选择

目标是减少“bytes → 大 dict/list → 结构校验 → 目标记录”的重复分配，保持同一数据语义。先在离线语料建立原型，不让新结构越过验证边界进入真实输入。

从 protocol/observation/adapters/wire.py、records.py、model.py 与 validation.py 列出类型、字段状态、引用、顺序及各层验证职责。

## 验证及边界

以整份观察 bytes 或一批已有不可变资料进入内核。内核持有紧凑事实与派生资料，返回小结果或只读视图；避免逐节点跨语言调用和逐字段回调 Python。跨边界转换、视图访问和释放全部计时。

明确原始缓冲区、原生图、Python 视图、观察、Element、诊断和取消对象各自持有关系。Python 视图存活时原生数据不得释放；观察淘汰后不因全局索引长期保留整个原生图。错误、部分构造和 session 关闭必须释放对应资源。

原件 `cua-docs:engineering-latency-optimization-20261107/phase-3-codec-and-native-core.zh-CN.md`。 内容摘要 `0429fd1004666057`。

[同月目录](INDEX.md)

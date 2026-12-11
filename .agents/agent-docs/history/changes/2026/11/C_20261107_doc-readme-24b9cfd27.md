---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase3-4/README.md"]
---

# 阶段 3 和阶段 4 原型采用记录

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

全局使用 orjson 替换现有 JSON · 边界语料出现大整数变 float、孤立 surrogate 被拒绝、键顺序与负零编码变化 · 不采用；不能以原生驱动通常不产生这些值为理由删除既有合同

msgspec 普通解码 · 合法录制数据的完整处理改善有限；surrogate、错误类型和特殊数值仍有差异 · 不增加产品依赖；保留原编码层，不引入兼容分支去追求小收益

## 验证及边界

codec_boundary_probe.py 显式绑定被测源码路径，使用录制的 168／79 节点腾讯会议观察，不构造 Computer、不打开 transport。每次处理包括：

全程开启自然 GC，四个 decoder 随机交错 20 轮。既有循环垃圾可能由下一轮触发回收，因此单个 variant 的 GC 归属不是精确因果分摊；最终主动 GC 另行报告，不声称它没有成本。该探针不包含系统采集、实际输入、IPC、磁盘 journal、线程调度或真实工具调用，不能命名为完整 SDK 时延。

原件涉及 采用结论、完整离线数据边界、B0 及阶段 2 后测量、codec 合同审查、现有资源审计、文件和复现。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase3-4/README.md`。 内容摘要 `629b110a7111ef95`。

[同月目录](INDEX.md)

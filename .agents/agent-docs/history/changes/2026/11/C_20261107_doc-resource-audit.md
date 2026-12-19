---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase3-4/resource-audit.md"]
---

# [macOS] 阶段 4 macOS 现有采集资源审计

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

没有发现值得在本轮默认增加的截图缓存或常驻采集机制。当前截图已只编码一次，共享指示流已经复用；可见大头是新目录和像素采样，这些职责必须保留。找到一处严格局部的 AX 同次目录解释重复，但纯计算探针收益小于 1 ms／168 节点量级，暂不建议为它修改 native collector。在更新后的真实完整调用剖析显示该项有意义前保留现实现。

这不是宣布所有原生工程开销已解决，也不是对 macOS 完整性能验收的替代。阶段 0／5 仍应使用实际版本、真实调用和既有 trace 验证整体收益与不劣化。

原件涉及 当前结论、已有能力及不应重复开发的部分、唯一具体候选与离线量化、计时缺口。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase3-4/resource-audit.md`。 内容摘要 `b591d8801f803cd7`。

[同月目录](INDEX.md)

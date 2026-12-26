---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d16-003-source-query-live/sibling-page-authority-review.zh-CN.md"]
---

# [macOS] macOS 语义路径的同页关系复用复核

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 6a3bebe9d6198983e616dbf42e24595c82065f36 基于 44a38903d6f82be70e94273bcdd7857bf040168b。复核未发现协议、窗口范围、顺序或预算的合入阻碍。性能与实际交付仍用同一私有窗口和同一签名驱动的实机对照验收。

复用仅发生在 macOS 语义路径查询的完整、已确认、无 cursor 的 AXChildren 首批。只处理相同源的 AXVisibleRows、AXVisibleCells 和 AXRows，并要求旧关系是有已知计数、零偏移、尚无任何已消费成员、cursor、缺槽或历史成员依据的 partial。新关系必须与旧计数相符、完整确认，所有 token 已由当前查询或本批实际采集。没有复用已完成关系或覆盖既有节点字段。 候选过滤和缓存

原件 `cua-docs:evidence/replay-200-20261108/catalog/d16-003-source-query-live/sibling-page-authority-review.zh-CN.md`。 内容摘要 `7304dc6c71685402`。

[同月目录](INDEX.md)

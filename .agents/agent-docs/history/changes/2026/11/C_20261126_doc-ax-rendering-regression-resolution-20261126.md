---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/ax-rendering-regression-resolution-20261126.zh-CN.md"]
---

# AX 渲染回归归因与修复 · 2026-11-26

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

11 月 25 日失败的 26 个 Python 用例已按原测试标识逐一复核，修复后全部通过。16 项需要改实现，10 项需要更新测试断言或夹具。两次完整运行都得到 3,141 项通过、4 项 Windows 专属跳过，另有 141 个子测试通过。前后两次报告收集到的测试标识及跳过集合完全相同。上轮记录 · 完整报告 · 逐项归因

1 · 完整的直接子节点和总行数均已读到，但冗余的行关系查询超时，压缩器丢掉表格布局，diff 随即把稳定的两行两格全部重发。现在仅在大纲的候选行清单与完整子节点中的行顺序一致、已报告行数相符时，继续使用表格布局；候选查询自身的超时仍记入详情。 · 第二次读取返回 Tree: unchanged。随后修改第二个单元格的标题会产生真实 diff。候选顺序、总数或子节点清单矛盾都保留原来的逐层展示。实现 · 回归

原件 `cua-docs:geo-a11y-compress/ax-rendering-regression-resolution-20261126.zh-CN.md`。 内容摘要 `bfdc6ed247b59416`。

[同月目录](INDEX.md)

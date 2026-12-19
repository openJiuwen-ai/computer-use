---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/rendered-diff-acceptance-20261126.zh-CN.md"]
---

# 无障碍增量观察的实现与验收

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

2026-11-26，工作树 ax-rendering-pipeline，基于 a3f4eb8f 及工作树已有的几何与能力渲染修改。验收通过本工作树的 SDK、MCP、Rust 读引擎合同 5，以及 macOS 开发裸驱动进行。读引擎二进制 SHA-256 前缀为 eb86b71720ab3c8a。

同一原生作用域内，以上次交付的观察为基线。正常增量观察取完整渲染所用的最终行序列，每行保存 SHA-256 指纹。用相同内容作为锚点，对齐重复行的出现次序，保留最长递增子序列，生成前后区间。正文按当前完整行输出，复合行中的行号、标签、开关号和状态一起保留。两个阶段复用同一份已渲染快照。算法在 Rust 进程内执行。

## 验证及边界

覆盖枚举换序、真阅读顺序变化、复合行状态变化、动作可用性与作用字段变化、唯一及歧义编号对应、部分枚举、基线落盘再恢复，以及附注裁剪。枚举长度 0 至 4、含三个可能行值的 14,641 对序列，逐个用区间编辑重建后帧，确认重复行、纯删除与移动的顺序。Python 套件包含 Windows、Linux 的数据样本；本次真实桌面验收平台为 macOS。Rust 结果 · Python 结果

原件涉及 比较合同、历史样本和对照、连续实读、回归边界。

原件 `cua-docs:geo-a11y-compress/rendered-diff-acceptance-20261126.zh-CN.md`。 内容摘要 `f8fa0bd98bab88c4`。

[同月目录](INDEX.md)

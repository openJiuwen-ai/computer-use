---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-comparison.md"]
---

# 最终大树对照：解锁后有效候选

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

名称/路径最近观察优先已解决一个明确的重复查询瓶颈，并保留 ID 和显式鲜查能力。大树鲜读仍约 5.25 秒，首次读并未提速；阶段 2 的局部复用没有在这组数据中证明整体鲜读明显改善，还需要面对记录构造、冻结、展示和暂存图的成本。

后续纯工程方向继续遵循原报告：只复用确证不可变的同对象派生数据、减少局部容器/类型分支和不必要临时持有，完整保留 37069 条 issue、验证顺序、取消/错误/清理语义及后端路线。不能把这份结果作为毫秒级鲜读 GA 已达成的证据，也不能把所有差异一概称为噪声。

## 机制与选择

两边都实际观察到 1029 个原生节点，500 个控件名称在原始事实和完整交付文本中齐全；五次鲜读各执行六个原生命令、1028 次 catalogue 与 attributes 计数。原生节点采集 read.complete=true、采集 issues 为空；输出的目录附属发现 partial 仍保留。五次都返回 unchanged diff，未请求/交付图片。

首次全文及五份 diff 经过仅应用 instance token的归一后逐字相同；没有归一字段、元素 ID、控件文本、顺序或覆盖信息。原始首读字符 42323→42324、diff 306→307，差异来自该运行 instance token 长度。结构化对照保留原文本相等判断和归一后的 hash。

## 验证及边界

同一脚本读取生产端 SDK/pipeline 时间，候选与 B0 均遵守 原分段边界说明，不相加父子 span。

最后 native scope 结束 → coverage · 1425.00 · 1417.00

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-comparison.md`。 内容摘要 `25afb7e1088250c2`。

[同月目录](INDEX.md)

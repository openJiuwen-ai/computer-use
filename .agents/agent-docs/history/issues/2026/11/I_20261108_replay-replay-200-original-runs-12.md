---
topics: ["performance"]
sources: ["cua_issues:historical/replay-200-original-runs.md#12"]
---

# D11-013 原题未通过 · 中途设置了 154×216 页面和背景，终态未完成居中裁切区，模型清掉参考线后未重建，超时且没有 PDF

200 项回放的历史复盘。按来源文件或批次日期登记。

中途设置了 154×216 页面和背景，终态未完成居中裁切区，模型清掉参考线后未重建，超时且没有 PDF

C1 未过 文档页面为154×216mm并包含居中148×210mm裁切区域；四边各有3mm出血背景。

C2 未过 裁切参考线与安全区参考线分别距裁切边3mm、10mm。

C3 未过 导出的card_bleed.pdf页面MediaBox为154×216mm；不要求PDF包含BleedBox字段。

来源 `cua_issues:historical/replay-200-original-runs.md#12`。

[同月目录](INDEX.md)

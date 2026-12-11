---
topics: ["project-evolution"]
relations:
  related: ["I_20261022_cua-0022"]
sources: ["cua_issues:issues/CUA-0136/issue.md"]
---

# [macOS] 冷 Chromium 恢复伪零光标导致写到原文错误位置

原问题号 `CUA-0136`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

实际 DOM 光标 3，准备后被写回 0，文字错入开头。


## 原记录的归因与证据

冷 AX 未真实暴露范围，旧恢复把其 0 值当真实范围，忽略聚焦后正确数据。


## 证据范围

P1 错位出自候选，不能推出旧正式制品相同错误。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0136/issue.md`。

[相关 · \[macOS\] 已准备好的空白VS Code编辑器全文替换被Select All稳定选区检查拒绝](../10/I_20261022_cua-0022.md) · [同月目录](INDEX.md)

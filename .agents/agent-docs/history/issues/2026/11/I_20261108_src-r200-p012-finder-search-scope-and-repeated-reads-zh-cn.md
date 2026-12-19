---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P012-finder-search-scope-and-repeated-reads.zh-CN.md"]
---

# Finder 搜索范围与重复观察

原始问题快照 `R200-P012-finder-search-scope-and-repeated-reads.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D02-006 的两次执行均得到正确的最终结果，并保留三个原始文件。两次都在当前文件夹范围建立之前通过工具栏输入查询，先读到了全盘结果，故效果通过、范围失败。第二轮的公开提示已经要求先限定范围，模型仍选了工具栏入口。工具栏空输入状态确实没有可选范围，这是可直接观察的应用入口差异。首轮工具与时间核验 · 第二轮输入与范围切换顺序

同机真实探针验证 Finder Find super+f 首先打开空查询、零结果的界面，并同时显示 This Mac 与 SearchTest 选项。该探针关闭后从原文件夹重新启动第三轮。第三轮提示明确选择 Find，要求在任何有结果的查询前确认范围。任务类型、日期和效果判据不变，已披露入口提示差异。只有整段调用均未提交全盘查询才判范围通过。零结果和范围控件


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P012-finder-search-scope-and-repeated-reads.zh-CN.md`。

[同月目录](INDEX.md)

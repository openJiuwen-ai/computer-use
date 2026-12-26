---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#47"]
---

# 没有工作窗时无法对实际应用内容元素执行定址动作

200 项回放的历史复盘。按来源文件或批次日期登记。

Dock 无工作窗情况下原内容可读取，但元素定址动作无路线。

D02-005 原任务准备和 P011 Worker01 新复现均出现同样现象。公开 Dock AX 树能读出 Trash 项，同一树把 press 列为它的动作。随后对确切元素执行普通单击，原生在定址范围准备阶段报告无输入接收者，效果为 none。直接在自有 Finder 窗口点侧栏 Trash 可以打开同一个真实视图

先实机确认确切 AX 元素与声明 AXPress，能力不扩至坐标、按键或无关动作。历史机制 R38。

来源 `cua_issues:historical/replay-200-mechanisms.md#47`。

[同月目录](INDEX.md)

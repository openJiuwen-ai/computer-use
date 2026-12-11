---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-06-fiji-macro-editor-exception.md"]
---

# VMRUN-ENV-06：Fiji新建宏编辑器出现Java异常

原始问题快照 `VMRUN-ENV-06-fiji-macro-editor-exception`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或运行环境；归因证据：已确认。

新建宏触发MacroAutoCompletionProvider NullPointerException且Active language None，故障域是Fiji宏编辑器/自动补全；正文后来能Run出Log/Results，截图错误不等于SDK根本不能输入。


## 定位或复核

状态：待协调者归因与优先级审核。

本轮事实（2026-10-29）：D16-045；新建宏时MacroAutoCompletionProvider NullPointerException。编辑器Active language None，元素press/click路线none；实际一次Run后Log五行、Results五行，CSV已存在。交付仍显示Running；管理者先保全work/图/封闭journal，再SIGTERM仅owned Fiji2054保证后续隔离。不得称自然运行完成。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-06-fiji-macro-editor-exception.md`。

[同月目录](INDEX.md)

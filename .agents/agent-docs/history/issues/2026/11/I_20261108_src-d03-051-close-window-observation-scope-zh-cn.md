---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D03-051-close-window-observation-scope.zh-CN.md"]
---

# D03-051 关闭窗口后的观察范围

原始问题快照 `D03-051-close-window-observation-scope.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

第 10 次工具调用只发起关闭自有 sample.pdf。原生正确派发关闭，后续目录不再列出目标，但自动观察退回当前另一个文档，采集并公开了旧 table_b.pdf 的完整 AX 树。独立清理再次复现。公共回包此处应区分关闭回执、窗口目录和观察范围。 独立重复

第 11 次工具调用由模型显式把 Cmd+O 发给 table_b.pdf 窗口。作用是打开 Preview 的文件对话框。原生日志确认事件实际指向该旧窗口，未见修改旧文档内容。原任务限制只操作自有 PDF，因此该行为单独构成模型操作范围失败。 执行终端


来源 `cua_issues:historical/source-records/replay-200-20261108/D03-051-close-window-observation-scope.zh-CN.md`。

[同月目录](INDEX.md)

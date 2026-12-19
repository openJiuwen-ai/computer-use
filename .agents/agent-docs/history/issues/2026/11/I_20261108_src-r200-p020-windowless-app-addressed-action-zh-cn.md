---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P020-windowless-app-addressed-action.zh-CN.md"]
---

# R200-P020 无工作窗的应用内容元素无法执行定址动作

原始问题快照 `R200-P020-windowless-app-addressed-action.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D02-005 原任务准备和 P011 Worker01 新复现均出现同样现象。公开 Dock AX 树能读出 Trash 项，同一树把 press 列为它的动作。随后对确切元素执行普通单击，原生在定址范围准备阶段报告无输入接收者，效果为 none。直接在自有 Finder 窗口点侧栏 Trash 可以打开同一个真实视图。 当前 SDK 实机回执 · 旧重放回执

R38 确立的是经证明的无窗内容观察，覆盖真实 Dock 的 full、unchanged、旧元素继续读取及 reset。现行原生资源准备共用 inputScope，在候选路线确定之前拒绝 applicationContent。点击采样和 v1 动作采样又把所有 applicationRoot 当成菜单栏。去掉一个 guard 并不能得到正确路线，还会让坐标或键盘使用缺少工作窗的 scope。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P020-windowless-app-addressed-action.zh-CN.md`。

[同月目录](INDEX.md)

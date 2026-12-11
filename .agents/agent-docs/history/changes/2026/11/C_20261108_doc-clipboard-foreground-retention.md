---
topics: ["input-routing", "foreground"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-001/evidence/clipboard-foreground-retention.zh-CN.md"]
---

# D13-060 定向粘贴的前台保留

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一次真实原任务里，Code 与 Wireshark 均为本轮自有进程。两条定向粘贴分别从另一应用的前台状态取得目标窗口，粘贴后均报告 retained。

e27 req764 · Code 菜单的定向点击准备取得前台。最后因真实鼠标不在菜单项范围未派发，AXCancel 清理并实际归还原前台。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-001/evidence/clipboard-foreground-retention.zh-CN.md`。 内容摘要 `ec94af0b7ea6908f`。

[同月目录](INDEX.md)

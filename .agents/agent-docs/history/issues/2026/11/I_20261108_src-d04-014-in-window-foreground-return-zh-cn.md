---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D04-014-in-window-foreground-return.zh-CN.md"]
---

# D04-014 Calendar 同窗日期切换保留了前台

原始问题快照 `D04-014-in-window-foreground-return.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务在 Calendar 的 11 月 2 日同一日视图实际隐藏和恢复 D04-B。两次操作用同一个复选框和窗口定向鼠标。每次都用实机图像和 AX 确认 D04-A 保留、D04-B 事件消失或恢复。模型额外把周视图切到日视图并定位日期。这次日期点击在原生请求 56 中把 Finder 454 切为 Calendar 429。之后的复选框路线没有全局输入和置前。本轮运行 · 独立最终观察

该次点击的原生归还状态是 retained，理由是 noProvenPersistentResult。当前策略在完成派发后要求新可见窗口能被确认为持久窗口，才归还原前台。此次变化发生在同一窗口，未满足这个条件。该分支与用户接管、输入计数待确认以及已识别为瞬态结果的分支分开。写后 AX diff 显示，同一窗口新增了 D04-Biweekly 事件检查器的节点 243–252。下一次 Escape 移除了这些节点，并报告 No Event Selected。Calendar 仍处于前台。当前证据不能确定检查器打开期间是否安全归还，但能确认面板结束后前台仍未归还。


来源 `cua_issues:historical/source-records/replay-200-20261108/D04-014-in-window-foreground-return.zh-CN.md`。

[同月目录](INDEX.md)

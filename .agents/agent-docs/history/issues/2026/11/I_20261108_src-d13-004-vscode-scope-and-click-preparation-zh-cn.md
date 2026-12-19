---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-004-vscode-scope-and-click-preparation.zh-CN.md"]
---

# D13-004 VS Code 部分暂存和界面范围

原始问题快照 `D13-004-vscode-scope-and-click-preparation.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker01 用 4b313ac 和原任务提示实机执行。退出 0，25 次 MCP 操作加一次会话重置。冻结源只有一个默认 Git hunk，但 VS Code 能独立暂存第 2 行所在的可视改动。第 16 次调用通过对精确 Code PID 39731、CG 2984 的进程定向点击执行 Stage Block。实机界面显示两个列表，Git 独立确认索引只有第 2 行的 greet 变化，工作区仍保留第 5 行的 add 变化。27 个冻结文件只变化了预期的索引，并新增了唯一暂存对象。任务结果通过。

随后两次核对索引的定向点击无输入派发，原生在确认前台后仍报 preparationUnavailable。公开回执没有说明剩余的准备条件。接下来模型显式使用全局点击，在屏幕 (105,227) 派发，前台从 Code 切到测试用 Calendar PID 429。最后模型用原 AX 引用的进程路线成功打开索引差异。全局操作范围失败，整体计失败。两次拒绝日志没有最终屏幕命中窗口的结构化采样，暂不能证明与后面的 Calendar 全局派发同因，也不能将该次日志视作遮挡诊断候选的正向验收。


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-004-vscode-scope-and-click-preparation.zh-CN.md`。

[同月目录](INDEX.md)

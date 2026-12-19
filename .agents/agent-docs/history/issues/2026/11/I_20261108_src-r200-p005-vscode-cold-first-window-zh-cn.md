---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P005-vscode-cold-first-window.zh-CN.md"]
---

# R200-P005 · 首次 App.read 中途出现工作窗时丢失观察

原始问题快照 `R200-P005-vscode-cold-first-window.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

前轮 R40 相邻缺口，本轮 Worker02 在基线 0780473 再次真实触发。VS Code 1.143.1 的同一次普通观察先发现空目录，再确认无应用根，随后得到新工作窗，并采集到该窗原 AX 节点。公共 API 在最后阶段仍落入无窗菜单分支并抛出 RuntimeError。核心操作只读，零输入。

候选 fd2352b 复用已有的工作窗范围采用和绑定，保留多个未选定窗口的目录语义。离线公开入口已红绿。候选的 VS Code 实机只见到了首次目录已经有窗的邻接初态，不能关闭原竞态。独立延迟首窗夹具用于继续测试同一原生读取机制，和原应用证据分别归档。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P005-vscode-cold-first-window.zh-CN.md`。

[同月目录](INDEX.md)

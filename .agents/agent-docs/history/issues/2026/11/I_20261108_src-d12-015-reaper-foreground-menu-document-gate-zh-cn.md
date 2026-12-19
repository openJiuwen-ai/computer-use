---
topics: ["foreground", "window-observation", "documentation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D12-015-reaper-foreground-menu-document-gate.zh-CN.md"]
---

# D12-015 前台 REAPER 菜单被文档准备拒绝

原始问题快照 `D12-015-reaper-foreground-menu-document-gate.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker01 实测使用 REAPER 7.64、SDK 243ec04ed55022f371c6d15ca62ab0cf8148b46e 和驱动 SHA-256 e4248069a9a1f7e7c7d21a6c88dcfd409471ee0e48fa65db2378e62de8532417。一次性项目的主窗口 PID 66208／CG 4597 在点击前后保持前台。原生 request 8 的窗口节点 AXDocument 为一次性项目的确切文件 URL。request 23／37／40 一致把 rootWindow=0 标作聚焦窗口，根目录发现完成。

菜单组的前后主窗截图哈希相同，比例都为 69.38344772083738 px/s。在同一进程与主窗从匹配基线执行 = 或 shift+=，两组定向键都将比例改为 83.19887296953382 px/s，全局事件为零。它们证明缩放功能和实测量有效，菜单 AXPress 本身尚未抵达应用。原任务 e30 “Zoom to selected media items” 以及 e43／e47 “Show action list” 也在同一个 SDK 准备条件上拒绝。实机三组对照 原任务 e30


来源 `cua_issues:historical/source-records/replay-200-20261108/D12-015-reaper-foreground-menu-document-gate.zh-CN.md`。

[同月目录](INDEX.md)

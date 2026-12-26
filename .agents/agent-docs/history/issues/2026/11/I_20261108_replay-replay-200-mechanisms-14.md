---
topics: ["foreground", "window-observation", "documentation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#14"]
---

# 已确认前台 REAPER 菜单遭多余文档门槛拒绝

200 项回放的历史复盘。按来源文件或批次日期登记。

前台同进程菜单仍要求文档窗口准备。

Worker01 实测使用 REAPER 7.64、SDK 243ec04ed55022f371c6d15ca62ab0cf8148b46e 和驱动 SHA-256 e4248069a9a1f7e7c7d21a6c88dcfd409471ee0e48fa65db2378e62de8532417。一次性项目的主窗口 PID 66208／CG 4597 在点击前后保持前台。原生 request 8 的窗口节点 AXDocument 为一次性项目的确切文件 URL。

6ce0a61 合入并经实机对照。

来源 `cua_issues:historical/replay-200-mechanisms.md#14`。

[同月目录](INDEX.md)

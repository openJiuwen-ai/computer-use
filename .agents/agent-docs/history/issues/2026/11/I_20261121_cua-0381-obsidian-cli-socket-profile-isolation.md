---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0381/issue.md"]
---

# [macOS] Obsidian 独立 profile 仍可能共用 macOS CLI socket

原问题号 `CUA-0381`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

同一账户下试验并行实例可能覆盖现有应用的 CLI 路径。


## 原记录的归因与证据

端点固定在主目录下 .obsidian-cli.sock，监听前与退出时都可能删除同一路径。


## 证据范围

未观察到实际相互删除；单次路径查询无互斥，未找到同账户同主目录的受支持端点重定向。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0381/issue.md`。

[同月目录](INDEX.md)

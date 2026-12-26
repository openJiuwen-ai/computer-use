---
topics: ["foreground", "window-observation"]
sources: ["cua_issues:issues/CUA-0126/issue.md"]
---

# [macOS] 普通标准关闭按钮在业务回调前用通用激活与 AXMain 抬窗

原问题号 `CUA-0126`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

兄弟先上盖原用户窗，原目标再上盖，窗口关闭回调此后发生。


## 原记录的归因与证据

原标准 AXCloseButton 被当普通按钮准备。


## 证据范围

脏文档确认采用应用自身窗口级呈现，独立处理。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0126/issue.md`。

[同月目录](INDEX.md)

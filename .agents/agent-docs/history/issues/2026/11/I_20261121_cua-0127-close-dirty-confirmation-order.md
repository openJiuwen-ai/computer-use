---
topics: ["foreground"]
relations:
  related: ["I_20261022_cua-0024"]
sources: ["cua_issues:issues/CUA-0127/issue.md"]
---

# [macOS] 未保存标准窗关闭后应用确认界面仍打断严格后台

原问题号 `CUA-0127`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

普通请求一次 AXPress 且 SDK 准备保序，应用确认在业务回调后 92 ms 越过守卫。


## 原记录的归因与证据

应用在真实 windowShouldClose 后按自己的机制显示保存确认，不由已移除的 SDK AXMain 准备触发。


## 证据范围

可能的低干扰应用确认和标准 NSDocument 后续阶段。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0127/issue.md`。

[相关 · \[macOS\] Preview父面板子树交付的路径字段被模态阻挡，显式模态Window字段可用](../10/I_20261022_cua-0024.md) · [同月目录](INDEX.md)

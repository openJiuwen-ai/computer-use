---
topics: ["input-routing"]
sources: ["cua_issues:issues/CUA-0216/issue.md"]
---

# [macOS] 原窗原点不变仅改变尺寸时滚轮被整框锁定拒绝

原问题号 `CUA-0216`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

已定位正确原视口，业务滚轮仍报 receiverChanged


## 原记录的归因与证据

本地坐标由屏幕点减原点，旧检查错误冻结整个窗框


## 证据范围

公开内层 Element.scroll 的定位移动与业务滚轮之间增高原窗，原点保持


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0216/issue.md`。

[同月目录](INDEX.md)

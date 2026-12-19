---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0116/issue.md"]
---

# [macOS] 授权静止窗口的 idle 回调省略几何导致此前有效帧不可用

原问题号 `CUA-0116`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

同一授权捕获已供一帧，静态时后续抓取无图。


## 原记录的归因与证据

把 idle 元数据缺失按新完整 frame 资格拒绝。


## 证据范围

真实单窗授权后静态复验。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0116/issue.md`。

[同月目录](INDEX.md)

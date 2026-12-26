---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:issues/CUA-0257/issue.md"]
---

# [macOS] Chromium 滚动首读祖先命中与冻结叶命中不一致

原问题号 `CUA-0257`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

穿透条件下原滚动区可用但两候选均零派发。


## 原记录的归因与证据

Chromium AX 命中可先同步返回缓存近似，后更新到实际叶。


## 证据范围

与祖先 scrollbar 影响窄口、布局更新后旧坐标失效分别取证。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0257/issue.md`。

[同月目录](INDEX.md)

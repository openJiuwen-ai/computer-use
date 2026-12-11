---
topics: ["window-observation"]
relations:
  related: ["I_20261121_cua-0174-hidden-chromium-first-tree-publication", "I_20261121_cua-0181-write-wait-wrong-window-signal"]
sources: ["cua_issues:issues/CUA-0263/issue.md"]
---

# [macOS] 写后首树补读丢失采集后的布局事件

原问题号 `CUA-0263`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

首树旧、等待中收到原窗布局事件，后续普通重读仍旧且未触发补读


## 原记录的归因与证据

用于触发恢复的基线被等待游标一起推进


## 证据范围

原版持续隐藏且没有原窗信号为独立开放项


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0263/issue.md`。

[相关 · \[macOS\] 持续逻辑隐藏 Chromium 首次纯树缺实际已打开字段](I_20261121_cua-0174-hidden-chromium-first-tree-publication.md) · [相关 · \[macOS\] 写后等原窗发布被兄弟通知或本窗中间焦点提前结束](I_20261121_cua-0181-write-wait-wrong-window-signal.md) · [同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALENDAR-STATE-01-modal-revalidation.md"]
---

# CALENDAR-STATE-01 — 观察后的App坐标仍被旧modal复核拒绝

原始问题快照 `CALENDAR-STATE-01-modal-revalidation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

App坐标在重新观察后仍因旧modal未复核而零派发；原窗口关联曾短暂丢失，后续元素导航成功只排除持续不可用。


## 定位或复核

状态：待归因，不与Cura/Prusa仅按错误文字合因。

D04-011/development84/Calendar/macOS26.5.2/68e，033、035使用App图坐标时返回旧modal无法复核/effectnone；fresh App read后仍出现。后续原元素导航完成月份/选取，原失败未重放。025–026关联临时丢失，028重新选择可观察实例恢复，尚未核实际窗口寿命。


来源 `cua_issues:historical/source-records/cua-dataset/CALENDAR-STATE-01-modal-revalidation.md`。

[同月目录](INDEX.md)

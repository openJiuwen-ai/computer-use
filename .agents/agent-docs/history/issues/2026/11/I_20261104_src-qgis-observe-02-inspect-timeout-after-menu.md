---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/QGIS-OBSERVE-02-inspect-timeout-after-menu.md"]
---

# QGIS-OBSERVE-02 — Inspect repeatedly times out after menu/keyboard sequence

原始问题快照 `QGIS-OBSERVE-02-inspect-timeout-after-menu`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

原耗时主要在native surfaces(10–18秒)后nodes余预算耗尽，排除仅Python最终展示；当前冗余hint子机制已修验，但旧各叶timing/status未留。


## 定位或复核

状态：待归因；临时隔离QGIS连续新任务，不是永久不可执行/已证环境或SDK根因。

2026-11-04 当前修复接续（正式base7c/d37，尚无补丁）：已核D15-061和D16-037均为development、不在holdout；只读这两个dev封存的精确超时span。新的已定位事实是主要时间已花在native inspect(kind=surfaces)：dev59/ex35的1359/1362分别17.795s/14.293s；dev60/ex22的528/531分别10.366s/15.538s，随后nodes534在余预算4.816s下超时。


来源 `cua_issues:historical/source-records/cua-dataset/QGIS-OBSERVE-02-inspect-timeout-after-menu.md`。

[同月目录](INDEX.md)

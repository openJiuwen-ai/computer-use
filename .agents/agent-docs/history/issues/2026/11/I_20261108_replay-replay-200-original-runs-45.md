---
topics: ["build-runtime", "performance"]
sources: ["cua_issues:historical/replay-200-original-runs.md#45"]
---

# D16-033 原题未通过 · 属性页操作反复迟滞，超时前未生成 GeoPackage，因此无从核对 CRS 和四点字段

200 项回放的历史复盘。按来源文件或批次日期登记。

属性页操作反复迟滞，超时前未生成 GeoPackage，因此无从核对 CRS 和四点字段。源文件不变

C1 未过 outputs/points_utm32.gpkg 存在且含一个点图层，要素数为 4。

C2 证据不足 新图层 CRS 为 EPSG:32632，属性表中 P1–P4 的 value 依次为 10、20、30、40。

确认固定窗同身份空父证据波动被 SDK 错判旧图，094faaf 有回归、未合入，缺匹配实机。写后 AX 超时也确实导致退役。Source 行不切页另有 QGIS 图形渲染占用主线程证据，缺同条件输入接收对照

来源 `cua_issues:historical/replay-200-original-runs.md#45`。

[同月目录](INDEX.md)

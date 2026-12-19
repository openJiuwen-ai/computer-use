---
topics: ["window-observation", "performance"]
sources: ["cua_issues:historical/replay-200-original-runs.md#46"]
---

# D16-035 原题未通过 · QGIS 两次在 Qt 无障碍缓存变更路径崩溃，重启后抵达保存面板但超时，无 CSV

200 项回放的历史复盘。按来源文件或批次日期登记。

QGIS 两次在 Qt 无障碍缓存变更路径崩溃，重启后抵达保存面板但超时，无 CSV。部分全局点击的实际接收者未能确认

C1 未过 outputs/landuse_stats.csv 存在且含 class、count、mean 三列。

C2 证据不足 forest 行 count=2、mean=15；urban 行 count=2、mean=35。

两个崩溃栈证明 QGIS/Qt AX 崩溃。没有独立对照证明是哪次 SDK 调用致崩，或在 SDK 之外是否同样发生。范围和 SDK 触发归因均证据不足

来源 `cua_issues:historical/replay-200-original-runs.md#46`。

[同月目录](INDEX.md)

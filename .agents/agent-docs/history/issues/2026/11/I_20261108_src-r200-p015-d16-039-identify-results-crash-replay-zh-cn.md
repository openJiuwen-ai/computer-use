---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P015-d16-039-identify-results-crash-replay.zh-CN.md"]
---

# D16-039 Identify Results 崩溃复验指南

原始问题快照 `R200-P015-d16-039-identify-results-crash-replay.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

以下为 2026-11-07 UTC。历史日志行号对应 模型 events.jsonl。Window 和 Element 数字用于回查旧日志，本轮以观察到的控件重新定位。

2–5 · 39–333 · 22:06:07.018 · 自有栅格已加载，Raster Calculator 已打开。向 Raster Calculator Expression（33）输入 ("multispectral@3" - "multispectral@1") / ("multispectral@3" + "multispectral@1")，输出路径（44）为自有 outputs/ndvi.tif，GeoTIFF，Extent 为当前 multispectral，勾选 Add result to project。


## 定位或复核

历史实际执行使用 QGIS 4.2.3、arm64、macOS 26.5.2 (25F84)、SDK 0e1c03af0ce92416566bd7773ace38276421ceae，驱动 SHA-256 a2f79a4f64b9794ed99aedab18e43f666caa3ce0ac9906bf2d18ab4e67acf6fe。按需用历史和当前 SDK 各做一轮，记录实际二进制版本及哈希。旧任务准备说明里的 3.34 LTR 是历史定义。实际进程和 .ips 均指向 4.2.3。运行元数据 · 系统崩溃报告

在专用 VM 的独立实验目录复制自有素材，使用与首轮一致的启动参数 --nologo --noversioncheck --hide-browser --profiles-path "$session/profiles" --profile replay-D16-039 --authdbdirectory "$session/auth" "$work/fixtures/geo/multispectral.tif"。启动前确认同一 QGIS 可执行文件没有既有进程，启动后记录真实 PID、启动时间、bundle、前台和窗口。原首轮 PID 9382 使用隔离 profile。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P015-d16-039-identify-results-crash-replay.zh-CN.md`。

[同月目录](INDEX.md)

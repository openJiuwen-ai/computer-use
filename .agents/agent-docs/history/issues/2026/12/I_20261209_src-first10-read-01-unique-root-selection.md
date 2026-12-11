---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/FIRST10-READ-01-unique-root-selection.md"]
---

# FIRST10-READ-01：唯一工作窗口要求重复选择

原始问题快照 `FIRST10-READ-01-unique-root-selection`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

系统设置只有一个已确认工作根窗口，但已确认归属的附属界面子树出现 AX 读取错误。公共范围解析将任意目录缺口都视为根窗口选择不确定，首次按应用名读取仍要求模型选择唯一候选。

修复位于 interaction/query/instances：唯一根及现有父链均已确认、缺口仅属于 macOS 附属界面遍历时，允许自动锚定该根。原始不完整说明保留；多根、未知父链及其他发现缺口维持原边界。


## 定位或复核

新 SDK 工作进程首次普通读取直接返回系统设置工作窗口及嵌套弹窗，仍保留附属发现不完整说明；机制与邻接回归、架构检查通过。

结论对应基线 9afcc2ed2c9917e719981bb0d1e73394d9757b85 加上述修复工作树。后续回归保留唯一根与附属读取缺口组合，并检查未知父、多根等相邻分支。


来源 `cua_issues:historical/source-records/cua-dataset/FIRST10-READ-01-unique-root-selection.md`。

[同月目录](INDEX.md)

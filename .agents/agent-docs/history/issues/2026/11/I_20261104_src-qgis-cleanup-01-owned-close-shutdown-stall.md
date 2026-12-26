---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/QGIS-CLEANUP-01-owned-close-shutdown-stall.md"]
---

# QGIS-CLEANUP-01：新自有 QGIS 的正常关闭后仍滞留与读取退役

原始问题快照 `QGIS-CLEANUP-01-owned-close-shutdown-stall`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

正常Quit后仍live，Close AX错误后Save提示、Don'tSave已发，最后inspect超时退役；shutdown sample定位QGIS3D thumbnail多层事件循环，实际以guarded TERM收尾。


## 定位或复核

状态：本轮已观测，责任待归因；无 SDK 补丁。自有进程最后按精确护栏 TERM 清理，正式门已通过资源释放与旧状态保护，不能写为正常 Quit 成功。与 QGIS-POINTER-03 的 core 首效分开，不预设同因。

2026-11-04，正式7c/f3、VM02 新 owned47600 / birth Wed Nov 4 12:02:30 2026 / 独立 pointer03-owned profile、auth 与四点 GeoJSON。014 新 Escape 清理后 properties 消失；015 app.pressKey('super+q') dispatched，3秒后及独立观察 main 仍在。


来源 `cua_issues:historical/source-records/cua-dataset/QGIS-CLEANUP-01-owned-close-shutdown-stall.md`。

[同月目录](INDEX.md)

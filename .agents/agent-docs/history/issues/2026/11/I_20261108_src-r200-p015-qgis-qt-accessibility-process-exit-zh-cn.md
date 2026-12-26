---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P015-qgis-qt-accessibility-process-exit.zh-CN.md"]
---

# QGIS Qt 无障碍进程崩溃

原始问题快照 `R200-P015-qgis-qt-accessibility-process-exit.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D16-035 用原始两份图层，在历史实际相同的 QGIS 4.2.3 和 SDK 0780473 上复跑。模型启动连接计算后，自有 QGIS PID8874 退出。系统报告 SIGABRT，QMacAccessibilityElement initWithId:role: 因越界触发 NSRangeException，经 QCocoaAccessibility::notifyAccessibilityUpdate 和 QAccessibleTable。

第二次重启后模型最终来到统计输出的 CSV Save/Go To 面板，但 601.2 秒到达任务期限，未生成 CSV。126 次桌面调用、258 张模型图像、17 次工具错误。两份源文件字节、设备、inode 和时间保持。应用范围写入可追到三次自有进程或其保存面板。部分全局点击发生在通知中心前台，现有轨迹无法证明其实际接收者，范围判未知。独立分项验收 · 真实调用与作用域审阅


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P015-qgis-qt-accessibility-process-exit.zh-CN.md`。

[同月目录](INDEX.md)

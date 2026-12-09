---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/QGIS-POINTER-03-renderer-popup-visual-click-no-effect.md"]
---

# QGIS-POINTER-03：新owned renderer popup的准确视觉点击派发后未选择

原始问题快照 `QGIS-POINTER-03-renderer-popup-visual-click-no-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

正确点的HID序列已发送，Qt Cocoa侧也记录了该鼠标，但QWidget popup viewport直到另一次Escape清理时才收到原事件，已把异常定位到原生接收至Qt控件消费的交接区间。


## 定位或复核

状态：当前准确目标首效已独立复现失败；新被动证据确认 Qt 原生层交接后，原鼠标事件直到不同的 Escape 清理意图时才进入 popup 控件，约晚125.7秒。一般 SDK 根因仍待归因，无补丁，未解决。独立于 QGIS-OBSERVE-02 观察超时与 QGIS-CHOICE-01 value-row 归属。

2026-11-04 既有development问题QGIS-OBSERVE-02的新独立修复cohort，source7c336f0f/d37、driverf3ebaf09c464bab71bd60383c9f05ba8bb74524394d67d8710828d1bce4060ff。


来源 `cua_issues:historical/source-records/cua-dataset/QGIS-POINTER-03-renderer-popup-visual-click-no-effect.md`。

[同月目录](INDEX.md)

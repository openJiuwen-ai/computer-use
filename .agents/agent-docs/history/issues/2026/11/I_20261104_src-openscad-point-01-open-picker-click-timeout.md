---
topics: ["input-routing", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/OPENSCAD-POINT-01-open-picker-click-timeout.md"]
---

# OPENSCAD-POINT-01：可见 Open 按钮坐标点击超时

原始问题快照 `OPENSCAD-POINT-01-open-picker-click-timeout`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

当前坐标发presenter而非真实service的P1已定位修验；旧566正确Open点超时无terminal，不能继承当前无超时端点机制。


## 定位或复核

状态：当前 capture/point service 端点缺陷（P1）已修复、原 API 首效验证并集成 cac5900a；旧566超时原因与派发／清理未知独立保留。

D15-042 第一续行的006原图为880×448文件选择器，gear.scad已选中，蓝色Open按钮包含坐标(824,416)。007正确调用 dlg.click(at=(824,416))，但13263ms后超时，750ms清理宽限内仍没有terminal响应；公开结果为可能已产生效果，后续read语句没有完成。


来源 `cua_issues:historical/source-records/cua-dataset/OPENSCAD-POINT-01-open-picker-click-timeout.md`。

[同月目录](INDEX.md)

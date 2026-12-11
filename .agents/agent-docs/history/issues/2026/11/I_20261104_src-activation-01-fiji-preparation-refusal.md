---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-ACTIVATION-01-fiji-preparation-refusal.md"]
---

# [macOS] MACOS-ACTIVATION-01：激活请求被接受后仍未确认前台，准备流程拒绝输入

原始问题快照 `MACOS-ACTIVATION-01-fiji-preparation-refusal`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

原Fiji及新QGIS激活helper accepted而真实foreground仍3074，后端守卫正确拒绝请求；Fiji独立标题HID后可输入。已证授权前台准备能力有兼容缺口，不是AXFrontmost未校验或请求漏发。


## 定位或复核

状态：待归因；原007／011拒绝仍未解决，唯一新自有context中原Element首次完整成功，无SDK补丁。

原独立开发复验 7df5227b4456 中，新 Fiji PID47151 的搜索替换007与窗口坐标点击011在 application activation before window preparation 拒绝，请求输入均未发送。007准备实际已有 AXFocused、进程焦点通知、AXMain、4个定向鼠标事件和激活调用，共8次PREPARE；011仅激活1次。所有请求拒绝均notDispatched、cleanup complete、pending空。完整closed证据已核，不能写成0原生动作或无副作用。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-ACTIVATION-01-fiji-preparation-refusal.md`。

[同月目录](INDEX.md)

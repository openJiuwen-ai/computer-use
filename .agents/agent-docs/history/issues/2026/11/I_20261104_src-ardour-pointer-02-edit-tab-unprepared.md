---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/ARDOUR-POINTER-02-edit-tab-unprepared.md"]
---

# ARDOUR-POINTER-02：正常Mixer图中Edit切换两次请求未派发

原始问题快照 `ARDOUR-POINTER-02-edit-tab-unprepared`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

两次Edit切换在请求运输前因准备不可用停止，原有前序停止/恢复/保存已发；不存在这两次鼠标发送后应用不消费的证据。


## 定位或复核

状态：待归因；未修复。priority: null。最终归属、优先级和关闭由 root 决定；本卡不以任务部分完成反推 SDK 缺陷。

118-8d / D12-056，Ardour9，worker01/exclusive，同driver1455f275…。055先停止、恢复两通道极性并保存（四项各自派发），再app.click(at=(1274,66))失败；其后read未运行。056独立读取当前Mixer图成功。057再app.click(at=(1273,66))同样拒绝，后续read未运行。


来源 `cua_issues:historical/source-records/cua-dataset/ARDOUR-POINTER-02-edit-tab-unprepared.md`。

[同月目录](INDEX.md)

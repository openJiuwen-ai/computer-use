---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/SCRIBUS-DRAG-01-scribus-frame-drag-no-effect.md"]
---

# SCRIBUS-DRAG-01：Scribus创建文本框拖动未见预期frame

原始问题快照 `SCRIBUS-DRAG-01-scribus-frame-drag-no-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

TextFrame53与StoryEditor68均为AXCheckBox，AXPress status0后仅勾选变化，业务首效未达。两次drag各完整派发24个HID事件并完成cleanup，原画框失败暂不单独归为drag机制缺陷。现7067的ready-physical偏好可能适用，但历史缺该hint的完整证据，当前原场景实际效果仍待验收。

四段原生操作、独立后态及当前分支核对。后续分别验证工具一次click→一次画框，以及已选框的StoryEditor一次click，记录各自实际效果。


## 定位或复核

状态：已修复并验证当前 qualified 路线；历史 Qt 内部原因与非 qualified 分支仍未知。

D11-072选择TextFrame53后009／010两次drag dispatched，未见frame依原report；D11-066／067有同类摘要，D11-068的App modal拒绝和Desktop效果未知分别保留，不能并作同一根因。


来源 `cua_issues:historical/source-records/cua-dataset/SCRIBUS-DRAG-01-scribus-frame-drag-no-effect.md`。

[同月目录](INDEX.md)

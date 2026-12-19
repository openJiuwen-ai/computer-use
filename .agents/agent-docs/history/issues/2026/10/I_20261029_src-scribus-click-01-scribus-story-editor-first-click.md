---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/SCRIBUS-CLICK-01-scribus-story-editor-first-click.md"]
---

# SCRIBUS-CLICK-01：Scribus Story Editor入口首次点击无确认效果

原始问题快照 `SCRIBUS-CLICK-01-scribus-story-editor-first-click`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

TextFrame53与StoryEditor68均为AXCheckBox，AXPress status0后仅勾选变化，业务首效未达。两次drag各完整派发24个HID事件并完成cleanup，原画框失败暂不单独归为drag机制缺陷。现7067的ready-physical偏好可能适用，但历史缺该hint的完整证据，当前原场景实际效果仍待验收。

四段原生操作、独立后态及当前分支核对。后续分别验证工具一次click→一次画框，以及已选框的StoryEditor一次click，记录各自实际效果。


来源 `cua_issues:historical/source-records/cua-dataset/SCRIBUS-CLICK-01-scribus-story-editor-first-click.md`。

[同月目录](INDEX.md)

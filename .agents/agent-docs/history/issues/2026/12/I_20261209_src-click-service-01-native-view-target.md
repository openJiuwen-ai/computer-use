---
topics: ["action-receipts", "input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-SERVICE-01-native-view-target.md"]
---

# [macOS] MACOS-CLICK-SERVICE-01: Native file-panel click stops at its service ancestor and dispatches to its presenter

原始问题快照 `MACOS-CLICK-SERVICE-01-native-view-target`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

Status: fixed by author 5053d557 (base Root920e6dd9), merged as Root 0b8a34de. Foreground and background complete Element.click verified. This is a current independent mechanism from MEDIA-WRITE-03, not a retrospective attribution of its historical timing.

Root18ba/854c on VM01: one retained offscreen target.srt Element.click now exposes the file through the repaired service wheel, but app AX hit returns its native-service AXSplitGroup ancestor. The strict hit selector rejects it as another control, so zero requested click down/up are sent.


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-SERVICE-01-native-view-target.md`。

[同月目录](INDEX.md)

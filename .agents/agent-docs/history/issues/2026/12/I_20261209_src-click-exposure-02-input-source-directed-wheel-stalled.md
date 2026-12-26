---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-EXPOSURE-02-input-source-directed-wheel-stalled.md"]
---

# [macOS] MACOS-CLICK-EXPOSURE-02：离屏输入源 cell 的定向滚动准备无进展

原始问题快照 `MACOS-CLICK-EXPOSURE-02-input-source-directed-wheel-stalled`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证，已集成 Root d97662f6；原离屏 Element 一次首效通过。

worker02，macOS 26.5.2 / 25F84，SDK 0b3212、签名 driver 084ac。System Settings → Keyboard → Input Sources → Add；English 已选，ABC–Extended 当前选中，右侧 U.S. 第15行存在但在可见范围外。一次公开 settings.element(691).click()（原 AXCell U.S.）应暴露并点击原 cell。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-EXPOSURE-02-input-source-directed-wheel-stalled.md`。

[同月目录](INDEX.md)

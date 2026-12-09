---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-DIRECTED-HOVER-01-window-move-not-forwarded-to-tracking-view.md"]
---

# [macOS] MACOS-DIRECTED-HOVER-01 — 定向 mouseMoved 到窗口但未到 hover 子视图

原始问题快照 `MACOS-DIRECTED-HOVER-01-window-move-not-forwarded-to-tracking-view`。日期 2026-11-03 采用来源标明的日期。

## 来源所载现象

状态：允许遗留第2类，原操作未修复。仅限当前冷启动 Cocoa tracking-view 的 App 坐标定向路线；独立新场景 Computer/HID 已证明可用。与 PRUSA-WIZARD-CLICK-01 独立，不据此关闭 Prusa 问题。

Rootcac590/driverce5d，独立 Cocoa HoverMotionProbe。普通NSWindow显式 acceptsMouseMovedEvents=true；子NSView使用 mouseMoved + mouseEnteredAndExited + activeInKeyWindow/inVisibleRect tracking area，只有mouseMoved更新hover，mouseUp选择此前hover。启动记录 appActive/keyWindow=true，selected0/hover-1，真实cursor在窗外。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-DIRECTED-HOVER-01-window-move-not-forwarded-to-tracking-view.md`。

[同月目录](INDEX.md)

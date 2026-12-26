---
topics: ["input-routing", "foreground", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-DRAG-FOCUS-01-held-gesture-key-window-change.md"]
---

# [macOS] MACOS-DRAG-FOCUS-01 — 已按下的窗口拖拽因键盘 key window 改变而中止

原始问题快照 `MACOS-DRAG-FOCUS-01-held-gesture-key-window-change`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：机制已修复并通过原公开操作首效验收；作者提交 c9d6fcb93bf22cc2e801b1e00d0e836b3e5807ac，root 已合入 2d08ba01。priority：null，最终优先级由 root 维护。此卡是独立机制，不关闭 KDENLIVE-DIVIDER-DRAG-01 或 GIMP-DRAG-01。

2026-11-02，exclusive。复用仓库 tests/fixtures/NativePointerProbe.swift，只增加 --drag-focus-transfer：原视图收到第一个 mouseDragged 时，使旁边不遮挡原路径的另一标准窗口成为 key window；没有改 AX 焦点报告、窗口几何或鼠标事件派发。


## 定位或复核

Kdenlive worker01 的真实分隔条 (600,521)→(600,420) 在旧版即一次生效且保持停靠。worker02 候选的后台分隔条 (480,402)→(480,300) 有独立准备与完整定向派发，但后台 PNG 未显示移动；缺少当时命中/消费证明，首效未确认，不计通过，也未证为本补丁回归。历史 Kdenlive (480,406) 是否选择标题栏仍不借本夹具追认；GIMP 的 drop/列表变化继续待归因。

证据：短记录、基线原回执、候选原回执与后图、同目录 baseline/candidate 原始 closed native JSONL、三份真实回调 state.json 与 native-tests/。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-DRAG-FOCUS-01-held-gesture-key-window-change.md`。

[同月目录](INDEX.md)

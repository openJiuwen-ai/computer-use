---
topics: ["input-routing", "build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-SCROLL-SERVICE-01-native-view-recipient.md"]
---

# [macOS] MACOS-SCROLL-SERVICE-01: Native file-panel wheel sent to the presenter instead of its service

原始问题快照 `MACOS-SCROLL-SERVICE-01-native-view-recipient`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

Status: fixed by author commit ccdccf8dfbbc8265b3a4c22f37acb514aecbd7bf. Author branch codex/repair-drag-controls-20261102, base Root51cd20a2（包含Code菜单修复；原cc071ad9与最终提交同patch）。

原 Shotcut Open File 横向列浏览器在后台和宿主置前两个独立初态，一次公开 panel.scroll("right", at=(600,200), pages=1) 均已定向派发但图/AX横条保持0。原点 app-AX 命中 public PID24160、actual PID24184、native window3645，父宿主window3644；旧指针事件仅发宿主24160/3644。仅使宿主置前不能恢复。不是已修 slow-visible 读回判断问题。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-SCROLL-SERVICE-01-native-view-recipient.md`。

[同月目录](INDEX.md)

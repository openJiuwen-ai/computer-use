---
topics: ["target-binding", "input-routing", "window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:96910e856ba98186fc5c5b4cdf245c3b808e86a8", "git:cua-programmatic-toolkit:557131a0f1c6543e20eb47b2fac7fd664ab91f55", "git:cua-programmatic-toolkit:a8095e8ddb83815927a7fbc713caca04cd0e0278"]
---

# [Windows] 前身 · [agent] Prefer native text replacement and validate semantic window identity 等 3 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs`、`src/tests`、`tools`、`skills`。

## [agent] Prefer native text replacement and validate semantic window identity

2026-09-27T16:42+08:00 · `96910e856ba98186fc5c5b4cdf245c3b808e86a8`

源码或验证入口 `src/tests/desktop-element-input.ts`、`src/backends/macos/Sources/ScreenCapture.swift`、`src/tests/fixtures/NonstandardWindowProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/96910e856ba98186fc5c5b4cdf245c3b808e86a8)

## [agent] Resolve hosted accessibility windows through native content identity

2026-09-27T17:36+08:00 · `557131a0f1c6543e20eb47b2fac7fd664ab91f55`

源码或验证入口 `src/tests/fixtures/HostedPanelProbe.swift`、`src/tests/fixtures/ConfirmPanelService.swift`、`src/backends/macos/Sources/ScreenCapture.swift`、`src/backends/macos/Sources/WindowSelection.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/557131a0f1c6543e20eb47b2fac7fd664ab91f55)

## [agent] Route windowless application menus without weakening document bindings

2026-09-27T18:24+08:00 · `a8095e8ddb83815927a7fbc713caca04cd0e0278`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/WindowlessMenuProbe.swift`、`src/backends/macos/Sources/NativeWindows.swift`、`src/backends/macos/Sources/ScreenCapture.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a8095e8ddb83815927a7fbc713caca04cd0e0278)

[同月目录](INDEX.md)

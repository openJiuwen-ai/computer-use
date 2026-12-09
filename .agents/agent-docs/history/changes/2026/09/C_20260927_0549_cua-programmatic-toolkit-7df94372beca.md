---
topics: ["foreground", "agent-integration", "window-observation"]
sources: ["git:cua-programmatic-toolkit:7df94372beca348881090abf3a35f3515de9ad19", "git:cua-programmatic-toolkit:3c20e84ba04af16cf721f3564d6d88e3035d5b77", "git:cua-programmatic-toolkit:f827704bb9a83ae8fc5d801c70953adeed041116", "git:cua-programmatic-toolkit:c02627d68c22e00cae103fe14ff885cc8a39e012", "git:cua-programmatic-toolkit:69c6393cd454f8e074a9f95388ff6c5e5b5b5280", "git:cua-programmatic-toolkit:1ed4a9bbe3e65e8268033122e51794e212415244", "git:cua-programmatic-toolkit:6f73ec94a3c2d639feffd291c15ea6a177eedaf4"]
---

# 前身 · [agent] Restore foreground before exiting on session hangup 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`src/tests`、`tools`。

## [agent] Restore foreground before exiting on session hangup

2026-09-27T05:49+08:00 · `7df94372beca348881090abf3a35f3515de9ad19`

源码或验证入口 `src/backends/macos/Sources/main.swift`、`src/tests/desktop-foreground-hangup.ts`、`docs/osworld-final-audit.zh-CN.md`、`docs/foreground-hangup-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7df94372beca348881090abf3a35f3515de9ad19)

## [agent] Record randomized cross-app OSWorld acceptance and virtual-focus repro

2026-09-27T09:54+08:00 · `3c20e84ba04af16cf721f3564d6d88e3035d5b77`

源码或验证入口 `src/tests/fixtures/VirtualFocus.html`、`docs/osworld-randomized-generalization.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3c20e84ba04af16cf721f3564d6d88e3035d5b77)

## [agent] Resolve virtual accessibility focus for compound text inputs

2026-09-27T10:38+08:00 · `f827704bb9a83ae8fc5d801c70953adeed041116`

源码或验证入口 `src/tests/desktop-virtual-focus.ts`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Sources/VirtualInputFocus.swift`、`docs/input-generalization-fixes.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f827704bb9a83ae8fc5d801c70953adeed041116)

## [agent] Identify the receiving window when foreground preparation is blocked

2026-09-27T10:57+08:00 · `c02627d68c22e00cae103fe14ff885cc8a39e012`

源码或验证入口 `src/backends/macos/Sources/ForegroundAssist.swift`、`docs/input-generalization-fixes.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c02627d68c22e00cae103fe14ff885cc8a39e012)

## [agent] Preserve foreground target modal transitions and verify VSIX installation

2026-09-27T12:49+08:00 · `69c6393cd454f8e074a9f95388ff6c5e5b5b5280`

源码或验证入口 `src/tests/desktop-foreground-assist.ts`、`src/tests/fixtures/ForegroundAssistProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`docs/agent-task-scope-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/69c6393cd454f8e074a9f95388ff6c5e5b5b5280)

## [agent] Verify WebKit input with explicit caret setup and foreground restoration

2026-09-27T12:49+08:00 · `1ed4a9bbe3e65e8268033122e51794e212415244`

源码或验证入口 `src/tests/desktop-web-input.ts`、`docs/web-editor-input-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1ed4a9bbe3e65e8268033122e51794e212415244)

## [agent] Restore foreground when native actions activate their target application

2026-09-27T15:31+08:00 · `6f73ec94a3c2d639feffd291c15ea6a177eedaf4`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/InactiveMenuProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`tools/acceptance/test-inactive-menu.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6f73ec94a3c2d639feffd291c15ea6a177eedaf4)

[同月目录](INDEX.md)

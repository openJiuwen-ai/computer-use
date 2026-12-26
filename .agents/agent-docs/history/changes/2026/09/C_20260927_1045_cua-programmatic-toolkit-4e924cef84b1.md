---
topics: ["input-routing", "agent-integration", "window-observation", "build-runtime", "foreground"]
sources: ["git:cua-programmatic-toolkit:4e924cef84b1c46930073a5181b6bef488594808", "git:cua-programmatic-toolkit:b62614b658eff7dc3d5fb191c4b1f35a7fea682b", "git:cua-programmatic-toolkit:976bdae651072fb99f7860ddc0eb15f9e5efc545", "git:cua-programmatic-toolkit:308380e0e21c15643baffc834cc3149f00ea34c2", "git:cua-programmatic-toolkit:9306dfda443425cac11c8f72b85568548945c3b0", "git:cua-programmatic-toolkit:211f6658063fa37fe593f18c799e4906e1529939", "git:cua-programmatic-toolkit:d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a"]
---

# 前身 · [agent] Validate actual pointer hits through harmless control layout changes 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/tests`、`docs`、`src/backends`、`skills`、`tools`。

## [agent] Validate actual pointer hits through harmless control layout changes

2026-09-27T10:45+08:00 · `4e924cef84b1c46930073a5181b6bef488594808`

源码或验证入口 `src/tests/desktop-element-input.ts`、`src/tests/fixtures/ElementInputProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/input-generalization-fixes.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4e924cef84b1c46930073a5181b6bef488594808)

## [agent] Release completed text-area clicks into window keyboard context

2026-09-27T10:47+08:00 · `b62614b658eff7dc3d5fb191c4b1f35a7fea682b`

源码或验证入口 `src/tests/desktop-stale-focus.ts`、`src/tests/fixtures/StaleFocusProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b62614b658eff7dc3d5fb191c4b1f35a7fea682b)

## [agent] Restore fractional pointer positions after foreground input

2026-09-27T13:20+08:00 · `976bdae651072fb99f7860ddc0eb15f9e5efc545`

源码或验证入口 `src/tests/desktop-context-menu.ts`、`src/tests/desktop-foreground-assist.ts`、`src/backends/macos/Sources/ForegroundAssist.swift`、`docs/foreground-assist-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/976bdae651072fb99f7860ddc0eb15f9e5efc545)

## [agent] Route row keyboard actions through the verified collection responder

2026-09-27T15:27+08:00 · `308380e0e21c15643baffc834cc3149f00ea34c2`

源码或验证入口 `src/tests/desktop-selection-keyboard.ts`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/collection-key-input-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/308380e0e21c15643baffc834cc3149f00ea34c2)

## [agent] Resolve attached input surfaces and wait for pointer readiness

2026-09-27T17:53+08:00 · `9306dfda443425cac11c8f72b85568548945c3b0`

源码或验证入口 `src/tests/fixtures/DelayedPointerProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`tools/acceptance/test-delayed-pointer.mjs`、`docs/pointer-readiness-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9306dfda443425cac11c8f72b85568548945c3b0)

## [agent] Preserve native control menu tracking during App keyboard input

2026-09-27T19:34+08:00 · `211f6658063fa37fe593f18c799e4906e1529939`

源码或验证入口 `src/backends/macos/Sources/Input.swift`、`src/backends/macos/Sources/Driver.swift`、`src/backends/macos/Sources/BackgroundEvents.swift`、`src/tests/fixtures/ControlMenuKeyboardProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/211f6658063fa37fe593f18c799e4906e1529939)

## [agent] Keep input-control clicks distinct from text-entry preparation

2026-09-27T20:14+08:00 · `d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a`

源码或验证入口 `src/tests/desktop-element-input.ts`、`src/tests/fixtures/InputClickProbe.swift`、`src/tests/fixtures/ElementInputProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a)

[同月目录](INDEX.md)

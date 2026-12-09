---
topics: ["input-routing", "foreground", "agent-integration", "window-observation"]
sources: ["git:cua-programmatic-toolkit:02f9e1d46716f2354cef86749b51a6d881855273", "git:cua-programmatic-toolkit:b7c2be3d4ca9da893195950773a025b26315c32d", "git:cua-programmatic-toolkit:5b9f4dba3ede1046513ee565abcf8f5f3fe5cc9c", "git:cua-programmatic-toolkit:476d22702c6adb8561946a0a2f0a2970a133ca89", "git:cua-programmatic-toolkit:d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984", "git:cua-programmatic-toolkit:57026c25a42a141d0b7ac6dad35dc4180468a52a", "git:cua-programmatic-toolkit:9614801e4538ebb0cb16b08dfedec17e312df3c3"]
---

# [Windows] 前身 · [agent] Route visible pointer targets without forcing keyboard focus 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/tests`、`src/backends`、`skills`、`package.json`。

## [agent] Route visible pointer targets without forcing keyboard focus

2026-09-27T00:53+08:00 · `02f9e1d46716f2354cef86749b51a6d881855273`

源码或验证入口 `src/tests/desktop-pointer-panel.ts`、`src/tests/fixtures/PointerPanelProbe.swift`、`src/backends/macos/Sources/PointerInput.swift`、`src/backends/macos/Sources/ForegroundAssist.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/02f9e1d46716f2354cef86749b51a6d881855273)

## [agent] Route App keys to the working window current responder

2026-09-27T01:21+08:00 · `b7c2be3d4ca9da893195950773a025b26315c32d`

源码或验证入口 `src/tests/desktop-keyboard-context.ts`、`src/tests/desktop-foreground-assist.ts`、`src/backends/macos/Sources/Driver.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b7c2be3d4ca9da893195950773a025b26315c32d)

## [agent] Support standalone scroll bars and verify Writer workflow

2026-09-27T02:01+08:00 · `5b9f4dba3ede1046513ee565abcf8f5f3fe5cc9c`

源码或验证入口 `src/tests/desktop-scroll.ts`、`src/tests/fixtures/ScrollProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5b9f4dba3ede1046513ee565abcf8f5f3fe5cc9c)

## [agent] Preserve background context menus through pointer input

2026-09-27T02:31+08:00 · `476d22702c6adb8561946a0a2f0a2970a133ca89`

源码或验证入口 `src/tests/desktop-context-menu.ts`、`src/tests/fixtures/ContextMenuProbe.swift`、`src/backends/macos/Sources/PointerInput.swift`、`src/backends/macos/Sources/ForegroundAssist.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/476d22702c6adb8561946a0a2f0a2970a133ca89)

## [agent] Verify native and visual drags with foreground assistance

2026-09-27T03:26+08:00 · `d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984`

源码或验证入口 `src/tests/desktop-drag.ts`、`tools/acceptance/README.md`、`docs/native-drag-diagnostics.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984)

## [agent] Click visible text glyphs without assuming input focus

2026-09-27T05:39+08:00 · `57026c25a42a141d0b7ac6dad35dc4180468a52a`

源码或验证入口 `src/tests/desktop-canvas-text-click.ts`、`src/tests/fixtures/CanvasTextClickProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/57026c25a42a141d0b7ac6dad35dc4180468a52a)

## [agent] Allow pointer activation of non-key windows

2026-09-27T07:29+08:00 · `9614801e4538ebb0cb16b08dfedec17e312df3c3`

源码或验证入口 `src/tests/desktop-pointer-panel.ts`、`src/tests/fixtures/PointerPanelProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`docs/non-key-window-pointer-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9614801e4538ebb0cb16b08dfedec17e312df3c3)

[同月目录](INDEX.md)

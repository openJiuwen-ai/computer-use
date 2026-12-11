---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:ed51a162e0f712572b328aff6cdc9dd8cad609e4", "git:cua-programmatic-toolkit:e6c09bf3e482843bdd5397e1c5517b85e94ebe39", "git:cua-programmatic-toolkit:2282ceb2c4e0ef7766302ba3ffb21f0e330c13d1", "git:cua-programmatic-toolkit:06d7a3e74a9ac52444ecf3653a060a6adc070c90", "git:cua-programmatic-toolkit:a00009e5069bcd916813b8aa922048d778807ae4", "git:cua-programmatic-toolkit:b0de2ddb597691daf11ad93eaa03ec9cced4570c", "git:cua-programmatic-toolkit:edf2f4c8fcc28ce108251bc6f4bd08921ef78c83"]
---

# [Windows] 前身 · [agent] Unify window existence checks and verify GIMP export 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs`、`src/tests`、`skills`、`src/scripts`。

## [agent] Unify window existence checks and verify GIMP export

2026-09-27T02:46+08:00 · `ed51a162e0f712572b328aff6cdc9dd8cad609e4`

源码或验证入口 `src/backends/macos/Sources/PointerInput.swift`、`src/tests/fixtures/WindowCatalogueProbe.swift`、`src/backends/macos/Sources/ScreenCapture.swift`、`src/backends/macos/Sources/ForegroundAssist.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ed51a162e0f712572b328aff6cdc9dd8cad609e4)

## [agent] Distinguish same-title windows with native document hints

2026-09-27T05:15+08:00 · `e6c09bf3e482843bdd5397e1c5517b85e94ebe39`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/desktop-document-discovery.ts`、`src/backends/macos/Sources/AppSelections.swift`、`src/backends/macos/Sources/NativeWindows.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e6c09bf3e482843bdd5397e1c5517b85e94ebe39)

## [agent] Separate observation coverage from displayed control values

2026-09-27T06:07+08:00 · `2282ceb2c4e0ef7766302ba3ffb21f0e330c13d1`

源码或验证入口 `src/client/snapshot.ts`、`src/observation/render.ts`、`src/tests/observation-contract.test.ts`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2282ceb2c4e0ef7766302ba3ffb21f0e330c13d1)

## [agent] Allow bound windows to select observed dialogs without retargeting

2026-09-27T06:33+08:00 · `06d7a3e74a9ac52444ecf3653a060a6adc070c90`

源码或验证入口 `docs/computer-use-api.d.ts`、`src/client/observation-store.ts`、`src/tests/window-scopes.test.ts`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/06d7a3e74a9ac52444ecf3653a060a6adc070c90)

## [agent] Refresh post-action images after bounded observations

2026-09-27T07:15+08:00 · `a00009e5069bcd916813b8aa922048d778807ae4`

源码或验证入口 `src/mcp/feedback.ts`、`src/tests/feedback.test.ts`、`docs/feedback-image-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a00009e5069bcd916813b8aa922048d778807ae4)

## [agent] Read confirmed subtrees despite conflicting window backlinks

2026-09-27T14:06+08:00 · `b0de2ddb597691daf11ad93eaa03ec9cced4570c`

源码或验证入口 `src/tests/desktop-subtree.ts`、`src/tests/fixtures/SubtreeProbe.swift`、`src/backends/macos/Sources/ObservedPath.swift`、`src/backends/macos/Sources/ObservedMenuPath.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b0de2ddb597691daf11ad93eaa03ec9cced4570c)

## [agent] Refresh inactive document menus before checking command availability

2026-09-27T15:29+08:00 · `edf2f4c8fcc28ce108251bc6f4bd08921ef78c83`

源码或验证入口 `src/tests/fixtures/InactiveMenuProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/inactive-menu-acceptance.zh-CN.md`、`tools/acceptance/test-inactive-menu.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/edf2f4c8fcc28ce108251bc6f4bd08921ef78c83)

[同月目录](INDEX.md)

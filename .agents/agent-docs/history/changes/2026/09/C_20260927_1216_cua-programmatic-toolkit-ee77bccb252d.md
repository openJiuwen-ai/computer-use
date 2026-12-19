---
topics: ["agent-integration"]
sources: ["git:cua-programmatic-toolkit:ee77bccb252d93e3b6c00016642b46ecd124bb6f", "git:cua-programmatic-toolkit:3ceb7ab74aecc0bc0d75e3454fbec9e0cfa2bbbc", "git:cua-programmatic-toolkit:5290f1b5163eeede9ab5047745d7086da270f2bc", "git:cua-programmatic-toolkit:fcbf5fff6088fb9630b490be6732e4c55ad8a5cc", "git:cua-programmatic-toolkit:1df87e11da1a8726422bc5dea3cae9feb45420ed", "git:cua-programmatic-toolkit:e153ae5f4da3857dcf72b8f1261e31777eb37a4a", "git:cua-programmatic-toolkit:fea3ab5909bb14c6515a75b86df11362a30d991d"]
---

# 前身 · [agent] Recognize standalone editable combo boxes and verify native input 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`src/tests`、`tools`、`package.json`。

## [agent] Recognize standalone editable combo boxes and verify native input

2026-09-27T12:16+08:00 · `ee77bccb252d93e3b6c00016642b46ecd124bb6f`

源码或验证入口 `src/tests/desktop-standalone-combo.ts`、`src/tests/fixtures/StandaloneComboProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`package.json` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ee77bccb252d93e3b6c00016642b46ecd124bb6f)

## [agent] Fall back to native replacement when Select All is unavailable

2026-09-27T12:23+08:00 · `3ceb7ab74aecc0bc0d75e3454fbec9e0cfa2bbbc`

源码或验证入口 `src/tests/desktop-standalone-combo.ts`、`src/tests/fixtures/StandaloneComboProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Sources/NativeTextReplacement.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3ceb7ab74aecc0bc0d75e3454fbec9e0cfa2bbbc)

## [agent] Record original CUA and Peekaboo input comparisons

2026-09-27T13:21+08:00 · `5290f1b5163eeede9ab5047745d7086da270f2bc`

源码或验证入口 `docs/input-generalization-fixes.zh-CN.md`、`docs/open-source-input-comparison.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5290f1b5163eeede9ab5047745d7086da270f2bc)

## [agent] Preserve uncertainty for conflicting text editing capabilities

2026-09-27T13:29+08:00 · `fcbf5fff6088fb9630b490be6732e4c55ad8a5cc`

源码或验证入口 `src/tests/desktop-web-input.ts`、`src/backends/macos/Sources/ControlCapabilities.swift`、`src/backends/macos/Tests/ControlCapabilitiesTests.swift`、`docs/web-editor-input-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fcbf5fff6088fb9630b490be6732e4c55ad8a5cc)

## [agent] Verify all selected OSWorld artifacts with pinned original metrics

2026-09-27T14:07+08:00 · `1df87e11da1a8726422bc5dea3cae9feb45420ed`

源码或验证入口 `docs/osworld-pinned-evaluation.zh-CN.md`、`docs/open-source-input-comparison.zh-CN.md`、`docs/semantic-controls-mvp-acceptance.zh-CN.md`、`docs/osworld-randomized-generalization.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1df87e11da1a8726422bc5dea3cae9feb45420ed)

## [agent] Parse display names independently of accessibility action metadata

2026-09-27T15:28+08:00 · `e153ae5f4da3857dcf72b8f1261e31777eb37a4a`

源码或验证入口 `src/tests/library.test.ts`、`src/examples/experience-packages/calculator/index.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e153ae5f4da3857dcf72b8f1261e31777eb37a4a)

## [agent] Record broad application acceptance and remaining GA gates

2026-09-27T16:10+08:00 · `fea3ab5909bb14c6515a75b86df11362a30d991d`

源码或验证入口 `docs/README.md`、`tools/acceptance/README.md`、`tools/acceptance/run-app-task.mjs`、`docs/nonstandard-window-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fea3ab5909bb14c6515a75b86df11362a30d991d)

[同月目录](INDEX.md)

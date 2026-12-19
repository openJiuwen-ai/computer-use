---
topics: ["foreground", "agent-integration", "verification", "window-observation"]
sources: ["git:cua-programmatic-toolkit:305874f0ed139024aa54e82925ada67cd4014bd9", "git:cua-programmatic-toolkit:b5de33d4fbe7f8cc297fe8a73ce72728b33985bc", "git:cua-programmatic-toolkit:0b95460b8f1f54a7a74824c6cf46d528264ff23e", "git:cua-programmatic-toolkit:01ee5f4a892f858c6e920feed38bca2ea3cf18e8", "git:cua-programmatic-toolkit:41a4be0b80a6f55bb19e66b88a93c64189c4ba44"]
---

# 前身 · [agent] Prepare focus when the reported input explicitly disagrees 等 5 项

2026-09-26 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs`、`src/tests`、`tools`、`README.md`。

## [agent] Prepare focus when the reported input explicitly disagrees

2026-09-26T15:02+08:00 · `305874f0ed139024aa54e82925ada67cd4014bd9`

源码或验证入口 `src/tests/desktop-focus-conflict.ts`、`src/tests/fixtures/FocusConflictProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/input-focus-conflict-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/305874f0ed139024aa54e82925ada67cd4014bd9)

## [agent] Record isolated task reruns and background input limits

2026-09-26T15:52+08:00 · `b5de33d4fbe7f8cc297fe8a73ce72728b33985bc`

源码或验证入口 `docs/osworld-followup-acceptance.zh-CN.md`、`docs/background-window-input-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b5de33d4fbe7f8cc297fe8a73ce72728b33985bc)

## [agent] Record input regression results and remaining shared focus limit

2026-09-26T19:04+08:00 · `0b95460b8f1f54a7a74824c6cf46d528264ff23e`

源码或验证入口 `docs/unicode-input-acceptance.zh-CN.md`、`docs/osworld-followup-acceptance.zh-CN.md`、`docs/background-window-input-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/0b95460b8f1f54a7a74824c6cf46d528264ff23e)

## [agent] Add opt-in foreground input with exact-window restoration

2026-09-26T21:40+08:00 · `01ee5f4a892f858c6e920feed38bca2ea3cf18e8`

源码或验证入口 `src/backends/macos/Sources/Input.swift`、`src/tests/desktop-foreground-assist.ts`、`src/backends/macos/Sources/Driver.swift`、`src/backends/macos/Sources/PointerInput.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/01ee5f4a892f858c6e920feed38bca2ea3cf18e8)

## [agent] Verify completed input independently of subsequent focus

2026-09-26T21:57+08:00 · `41a4be0b80a6f55bb19e66b88a93c64189c4ba44`

源码或验证入口 `src/backends/macos/Sources/Input.swift`、`src/tests/desktop-foreground-assist.ts`、`src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/ForegroundAssistProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/41a4be0b80a6f55bb19e66b88a93c64189c4ba44)

[同月目录](INDEX.md)

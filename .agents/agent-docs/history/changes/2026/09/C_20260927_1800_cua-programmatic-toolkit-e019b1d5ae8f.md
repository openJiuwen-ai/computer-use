---
topics: ["agent-integration", "verification"]
sources: ["git:cua-programmatic-toolkit:e019b1d5ae8ffb248ad36507fa11d86799803301", "git:cua-programmatic-toolkit:e2044ce43366530b697976d7d659fc20555eba62", "git:cua-programmatic-toolkit:508012ff3946d60a2d76c63c931dbd76292065e7", "git:cua-programmatic-toolkit:4655560a0347fa2c0e1e1d5cf11bc15401d79e5f", "git:cua-programmatic-toolkit:6ff3219dbd4ab23e7aa5c39919c44a960ad936d9", "git:cua-programmatic-toolkit:729dfe3702231ee5ea0fc829d8c7e965aadb9688", "git:cua-programmatic-toolkit:29bb45ca7299158a9f18d2bfbcfa2bfa8b0b05dd"]
---

# [macOS] 前身 · [agent] Keep MCP diagnostics from aborting completed tool calls 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`src/tests`、`tools`、`skills`。

## [agent] Keep MCP diagnostics from aborting completed tool calls

2026-09-27T18:00+08:00 · `e019b1d5ae8ffb248ad36507fa11d86799803301`

源码或验证入口 `tools/react_demo/agent.mjs`、`tools/react_demo/tests/agent.test.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e019b1d5ae8ffb248ad36507fa11d86799803301)

## [agent] Make isolated Agent tests work after a root-only install

2026-09-27T18:02+08:00 · `e2044ce43366530b697976d7d659fc20555eba62`

源码或验证入口 `tools/react_demo/tests/agent.test.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e2044ce43366530b697976d7d659fc20555eba62)

## [agent] Record broader task outcomes and clean-install GA gaps

2026-09-27T18:04+08:00 · `508012ff3946d60a2d76c63c931dbd76292065e7`

源码或验证入口 `docs/pointer-readiness-acceptance.zh-CN.md`、`docs/general-availability-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/508012ff3946d60a2d76c63c931dbd76292065e7)

## [agent] Diagnose missing application registrations and record desktop mode limits

2026-09-27T18:30+08:00 · `4655560a0347fa2c0e1e1d5cf11bc15401d79e5f`

源码或验证入口 `src/backends/macos/Sources/BackgroundTarget.swift`、`docs/windowless-menu-acceptance.zh-CN.md`、`docs/general-availability-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4655560a0347fa2c0e1e1d5cf11bc15401d79e5f)

## [agent] Preserve proven process lifetimes when AppKit registration is unavailable

2026-09-27T18:55+08:00 · `6ff3219dbd4ab23e7aa5c39919c44a960ad936d9`

源码或验证入口 `src/backends/macos/Sources/BackgroundTarget.swift`、`src/backends/macos/Tests/ApplicationRegistrationTests.swift`、`src/scripts/test-macos.mjs`、`docs/application-registration-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6ff3219dbd4ab23e7aa5c39919c44a960ad936d9)

## [agent] Prepare the replaced control for subsequent App input

2026-09-27T18:59+08:00 · `729dfe3702231ee5ea0fc829d8c7e965aadb9688`

源码或验证入口 `src/tests/desktop-app-selection.ts`、`src/tests/fixtures/WindowProbe.swift`、`src/tests/desktop-keyboard-context.ts`、`src/backends/macos/Sources/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/729dfe3702231ee5ea0fc829d8c7e965aadb9688)

## [agent] Preserve search-field editing events during replacement and clearing

2026-09-27T20:22+08:00 · `29bb45ca7299158a9f18d2bfbcfa2bfa8b0b05dd`

源码或验证入口 `src/tests/fixtures/SearchInputProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Sources/NativeTextReplacement.swift`、`src/backends/macos/Tests/NativeTextReplacementTests.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/29bb45ca7299158a9f18d2bfbcfa2bfa8b0b05dd)

[同月目录](INDEX.md)

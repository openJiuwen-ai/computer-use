---
topics: ["input-routing", "window-observation", "agent-integration", "performance", "foreground"]
sources: ["git:cua-programmatic-toolkit:cf33580d2ef0d10fe12d3e00c26e421ad296356d", "git:cua-programmatic-toolkit:ca1b52eb0178f1c7330894149eeb59c05ad510dd", "git:cua-programmatic-toolkit:2b30fa9e74cf965b1ed9e2611bed49ea4fd8798a", "git:cua-programmatic-toolkit:3e0eb16d40edd9e0c55742670f12b8db11eb3181"]
---

# 前身 · [agent] Keep keyboard recipient caches within their native window boundary 等 4 项

2026-09-24 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/tests`、`docs`、`package.json`、`skills`。

## [agent] Keep keyboard recipient caches within their native window boundary

2026-09-24T09:42+08:00 · `cf33580d2ef0d10fe12d3e00c26e421ad296356d`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/backends/macos/Sources/ScreenCapture.swift`、`src/backends/macos/Sources/WindowSelection.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cf33580d2ef0d10fe12d3e00c26e421ad296356d)

## [agent] Verify scoped keyboard context with a real two-window responder chain

2026-09-24T09:50+08:00 · `ca1b52eb0178f1c7330894149eeb59c05ad510dd`

源码或验证入口 `src/tests/desktop-keyboard-context.ts`、`src/tests/fixtures/KeyboardContextProbe.swift`、`package.json`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ca1b52eb0178f1c7330894149eeb59c05ad510dd)

## [agent] Prepare keyboard focus after native selection and retain failed input intent

2026-09-24T12:39+08:00 · `2b30fa9e74cf965b1ed9e2611bed49ea4fd8798a`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/desktop-selection-keyboard.ts`、`src/tests/fixtures/SelectionKeyboardProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2b30fa9e74cf965b1ed9e2611bed49ea4fd8798a)

## [agent] Separate native menu opening from primary element clicks

2026-09-24T13:27+08:00 · `3e0eb16d40edd9e0c55742670f12b8db11eb3181`

源码或验证入口 `src/protocol/types.ts`、`src/client/computer.ts`、`src/tests/feedback.test.ts`、`src/tests/open-menu.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3e0eb16d40edd9e0c55742670f12b8db11eb3181)

[同月目录](INDEX.md)

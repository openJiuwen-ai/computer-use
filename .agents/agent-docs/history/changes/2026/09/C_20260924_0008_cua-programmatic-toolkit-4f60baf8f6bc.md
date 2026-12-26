---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:4f60baf8f6bcc78b450d27a39fb5d5bb8d20713b", "git:cua-programmatic-toolkit:7258bb07a8e916dfd5d595d681b7f2cd2e6d831d", "git:cua-programmatic-toolkit:d483fed7e92e73e8746690984f6b3342784efce1", "git:cua-programmatic-toolkit:6e65b98db7e810c5c9bebf1ce89dc7a522bc714f", "git:cua-programmatic-toolkit:63fb6db1e0ccd54048449b4ea66bec7418ac074e", "git:cua-programmatic-toolkit:910028415834edbb74d133d95cb202963772e737", "git:cua-programmatic-toolkit:3a38a269173d0adc50531cc7797d72356f05430f"]
---

# 前身 · [agent] Preserve delivered coordinate frames across identical window reads 等 7 项

2026-09-24 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/tests`、`docs`、`src/client`、`skills`。

## [agent] Preserve delivered coordinate frames across identical window reads

2026-09-24T00:08+08:00 · `4f60baf8f6bcc78b450d27a39fb5d5bb8d20713b`

源码或验证入口 `src/tests/mcp.test.ts`、`src/tests/feedback.test.ts`、`src/client/observation-store.ts`、`src/tests/visual-frame-lifetime.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4f60baf8f6bcc78b450d27a39fb5d5bb8d20713b)

## [agent] Add opt-in input window routing diagnostics

2026-09-24T00:17+08:00 · `7258bb07a8e916dfd5d595d681b7f2cd2e6d831d`

源码或验证入口 `src/backends/macos/Sources/ScreenCapture.swift`、`src/backends/macos/Sources/BackgroundEvents.swift`、`src/backends/macos/Sources/BackgroundTarget.swift`、`src/tests/fixtures/WindowFocusDiagnosticProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7258bb07a8e916dfd5d595d681b7f2cd2e6d831d)

## [agent] Keep valid observations after rejected read parameters

2026-09-24T00:23+08:00 · `d483fed7e92e73e8746690984f6b3342784efce1`

源码或验证入口 `src/client/computer.ts`、`src/tests/desktop-subtree.ts`、`src/tests/read-rejection.test.ts`、`src/backends/macos/Sources/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d483fed7e92e73e8746690984f6b3342784efce1)

## [agent] Preserve unknown native child totals in viewport observations

2026-09-24T01:13+08:00 · `6e65b98db7e810c5c9bebf1ce89dc7a522bc714f`

源码或验证入口 `src/tests/observation-contract.test.ts`、`src/backends/macos/Sources/AccessibilityTree.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Tests/AccessibilityTreeTests.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6e65b98db7e810c5c9bebf1ce89dc7a522bc714f)

## [agent] Preserve observations when native viewport counts change

2026-09-24T01:23+08:00 · `63fb6db1e0ccd54048449b4ea66bec7418ac074e`

源码或验证入口 `src/tests/observation-contract.test.ts`、`src/backends/macos/Sources/AccessibilityTree.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Tests/AccessibilityTreeTests.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/63fb6db1e0ccd54048449b4ea66bec7418ac074e)

## [agent] Render printed observations without expanding screenshot bytes

2026-09-24T04:54+08:00 · `910028415834edbb74d133d95cb202963772e737`

源码或验证入口 `src/tests/mcp.test.ts`、`src/client/computer.ts`、`skills/computer-use/SKILL.md`、`docs/computer-use-api.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/910028415834edbb74d133d95cb202963772e737)

## [agent] Expose application menu context separately from the viewed document

2026-09-24T05:00+08:00 · `3a38a269173d0adc50531cc7797d72356f05430f`

源码或验证入口 `src/client/snapshot.ts`、`src/observation/observation.ts`、`docs/computer-use-protocol.d.ts`、`src/tests/application-menu.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3a38a269173d0adc50531cc7797d72356f05430f)

[同月目录](INDEX.md)

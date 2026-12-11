---
topics: ["window-observation", "agent-integration", "verification", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:4336f03e9cc7deaa74a55cadf19b012790518be0", "git:cua-programmatic-toolkit:eb0230035f8e6f2a40d22a945dca0048ba425818", "git:cua-programmatic-toolkit:01796f0c12048d06f5212a091311c0dbddb326e7", "git:cua-programmatic-toolkit:2352984582a056914bfc46476bb185d93d88928e", "git:cua-programmatic-toolkit:5f8a1904ec09bbab436fd301ec47bef159a5caf4", "git:cua-programmatic-toolkit:caf57cf8e672a07171a17b86a02ab7b76d6a098d", "git:cua-programmatic-toolkit:32298d6cdeeb6f12a94b76bf7871c5af265ee959"]
---

# [Windows] 前身 · [agent] Recognize declared accessibility surfaces independently of window roles 等 7 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs`、`src/tests`、`tools`、`src/client`。

## [agent] Recognize declared accessibility surfaces independently of window roles

2026-09-27T16:01+08:00 · `4336f03e9cc7deaa74a55cadf19b012790518be0`

源码或验证入口 `src/backends/macos/Sources/ScreenCapture.swift`、`src/tests/fixtures/NonstandardWindowProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/nonstandard-window-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4336f03e9cc7deaa74a55cadf19b012790518be0)

## [agent] Update native acceptance fixtures for explicit working-window selection

2026-09-27T16:09+08:00 · `eb0230035f8e6f2a40d22a945dca0048ba425818`

源码或验证入口 `src/tests/desktop-containment.ts`、`src/tests/fixtures/NativeWindowInput.swift`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/eb0230035f8e6f2a40d22a945dca0048ba425818)

## [agent] Align bound-window acceptance with explicit selection and closure semantics

2026-09-27T18:24+08:00 · `01796f0c12048d06f5212a091311c0dbddb326e7`

源码或验证入口 `src/tests/desktop-bound-windows.ts`、`docs/general-availability-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/01796f0c12048d06f5212a091311c0dbddb326e7)

## [agent] Verify clean-release app observations and real MCP reconnects

2026-09-27T19:41+08:00 · `2352984582a056914bfc46476bb185d93d88928e`

源码或验证入口 `tools/acceptance/README.md`、`tools/acceptance/test-mcp-reconnect.mjs`、`docs/general-availability-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2352984582a056914bfc46476bb185d93d88928e)

## [agent] Keep post-action feedback attached to the App when its first window binds

2026-09-27T21:12+08:00 · `5f8a1904ec09bbab436fd301ec47bef159a5caf4`

源码或验证入口 `src/mcp/feedback.ts`、`src/client/computer.ts`、`src/client/feedback.ts`、`src/client/observations.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5f8a1904ec09bbab436fd301ec47bef159a5caf4)

## [agent] Keep native menu surfaces separate from persistent working windows

2026-09-27T21:35+08:00 · `caf57cf8e672a07171a17b86a02ab7b76d6a098d`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/WindowlessMenuProbe.swift`、`src/backends/macos/Sources/AppSelections.swift`、`src/backends/macos/Sources/NativeWindows.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/caf57cf8e672a07171a17b86a02ab7b76d6a098d)

## [agent] Open declared native submenus through their semantic menu action

2026-09-27T21:52+08:00 · `32298d6cdeeb6f12a94b76bf7871c5af265ee959`

源码或验证入口 `src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Sources/NativeClickAction.swift`、`src/backends/macos/Tests/NativeClickActionTests.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/32298d6cdeeb6f12a94b76bf7871c5af265ee959)

[同月目录](INDEX.md)

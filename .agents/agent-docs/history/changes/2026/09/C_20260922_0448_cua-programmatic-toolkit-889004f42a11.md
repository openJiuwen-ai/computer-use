---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:889004f42a11388bf61f83fe3ebe82f358827a25", "git:cua-programmatic-toolkit:02907a83368039bcafdaa6f07c767d539ee7db1e", "git:cua-programmatic-toolkit:a65361a0c27e1cafea6b49394a7fd734e71de978", "git:cua-programmatic-toolkit:1736579f0369fd3dc9606ae647a68776c160bb8b", "git:cua-programmatic-toolkit:f58b4ec8afe8c552324ba952885142b9dde93f2a", "git:cua-programmatic-toolkit:3a13be26d374915640842c26bb2c03fdc4c3e5ae", "git:cua-programmatic-toolkit:f8bd4a35fc6b72b05f7b504f6145d1758a5e35c4"]
---

# 前身 · [agent] Observe the desktop with a multi-display canvas and native window catalogue 等 7 项

2026-09-22 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/tests`、`docs`、`src/backends`、`src/client`、`tools`。

## [agent] Observe the desktop with a multi-display canvas and native window catalogue

2026-09-22T04:48+08:00 · `889004f42a11388bf61f83fe3ebe82f358827a25`

源码或验证入口 `src/mcp/runtime.ts`、`src/client/images.ts`、`src/protocol/types.ts`、`src/tests/mcp.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/889004f42a11388bf61f83fe3ebe82f358827a25)

## [agent] Add exclusive desktop input with shared event delivery and observation feedback

2026-09-22T05:24+08:00 · `02907a83368039bcafdaa6f07c767d539ee7db1e`

源码或验证入口 `src/mcp/feedback.ts`、`src/protocol/types.ts`、`src/tests/mcp.test.ts`、`src/client/computer.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/02907a83368039bcafdaa6f07c767d539ee7db1e)

## [agent] Align human debugger with v3 observation and target lifetimes

2026-09-22T05:54+08:00 · `a65361a0c27e1cafea6b49394a7fd734e71de978`

源码或验证入口 `tools/human_demo/README.md`、`tools/human_demo/web/app.js`、`tools/human_demo/worker.mjs`、`tools/human_demo/session.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a65361a0c27e1cafea6b49394a7fd734e71de978)

## [agent] Share observations by native application instance across aliases

2026-09-22T06:05+08:00 · `1736579f0369fd3dc9606ae647a68776c160bb8b`

源码或验证入口 `src/protocol/types.ts`、`src/client/computer.ts`、`src/client/connection.ts`、`src/client/observations.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1736579f0369fd3dc9606ae647a68776c160bb8b)

## [agent] Unify public observation types and check v3 API conformance

2026-09-22T06:08+08:00 · `f58b4ec8afe8c552324ba952885142b9dde93f2a`

源码或验证入口 `src/index.ts`、`src/protocol/types.ts`、`src/client/computer.ts`、`docs/computer-use-api.d.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f58b4ec8afe8c552324ba952885142b9dde93f2a)

## [agent] Validate v3 window and visual input on a macOS VM

2026-09-22T08:00+08:00 · `3a13be26d374915640842c26bb2c03fdc4c3e5ae`

源码或验证入口 `src/tests/desktop-visual-input.ts`、`src/tests/desktop-bound-windows.ts`、`src/tests/desktop-action-intents.ts`、`src/tests/fixtures/WindowProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3a13be26d374915640842c26bb2c03fdc4c3e5ae)

## [agent] Validate v3 auxiliary windows and desktop gestures

2026-09-22T08:39+08:00 · `f8bd4a35fc6b72b05f7b504f6145d1758a5e35c4`

源码或验证入口 `src/tests/desktop-drag.ts`、`src/tests/desktop-scroll.ts`、`src/tests/fixtures/DragProbe.swift`、`src/backends/macos/Sources/PointerInput.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f8bd4a35fc6b72b05f7b504f6145d1758a5e35c4)

[同月目录](INDEX.md)

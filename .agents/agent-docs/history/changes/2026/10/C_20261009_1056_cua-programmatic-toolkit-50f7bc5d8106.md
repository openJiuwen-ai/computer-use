---
topics: ["input-routing", "agent-integration", "window-observation"]
sources: ["git:cua-programmatic-toolkit:50f7bc5d810682d7083dd9c1d087c4ca92e8fa2c", "git:cua-programmatic-toolkit:b3a6df443894b0ce1b354e67a1de2946483f8c80", "git:cua-programmatic-toolkit:8ed8fbe59c4807881f09ca508f9935c41d959211"]
---

# 前身 · [agent] Apply glass cursor artwork to native and browser pointers 等 3 项

2026-10-09 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/archive`、`tests/desktop`、`tests/fixtures`、`docs/design`。

## [agent] Apply glass cursor artwork to native and browser pointers

2026-10-09T10:56+08:00 · `50f7bc5d810682d7083dd9c1d087c4ca92e8fa2c`

源码或验证入口 `src/backends/macos/Sources/Preview/AgentPointerAssets.swift`、`src/backends/macos/Sources/Preview/AgentPointerAppearance.swift`、`src/backends/macos/Tests/AgentPointerGeometryTests.swift`、`src/backends/macos/Tests/AgentPointerAppearanceTests.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/50f7bc5d810682d7083dd9c1d087c4ca92e8fa2c)

## [control] Separate AX, pointer and keyboard routes for interaction surfaces

2026-10-09T20:39+08:00 · `b3a6df443894b0ce1b354e67a1de2946483f8c80`

Keep native actions independent of pixel and keyboard mappings, and resolve popover input through its actual surface or responder window.

源码或验证入口 `src/client/connection.ts`、`src/backends/linux/tests/test_runtime.py`、`src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/linux/src/computer_use_linux/x11.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b3a6df443894b0ce1b354e67a1de2946483f8c80)

## [agent] Keep the virtual pointer visible through native window compositing

2026-10-09T20:40+08:00 · `8ed8fbe59c4807881f09ca508f9935c41d959211`

Let WindowServer handle transparent and opaque occlusion, follow exact popup geometry, and restore a recent observed window only after the interaction surface disappears. Add pixel-level fixtures and acceptance records.

源码或验证入口 `src/backends/macos/Sources/Preview/AgentPointer.swift`、`src/backends/macos/Sources/Preview/AgentPointerGeometry.swift`、`tests/desktop/test-pointer-stability.mjs`、`tests/fixtures/AgentPointerStabilityProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8ed8fbe59c4807881f09ca508f9935c41d959211)

[同月目录](INDEX.md)

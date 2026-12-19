---
topics: ["target-binding", "foreground", "window-observation", "agent-integration", "verification"]
sources: ["git:cua-programmatic-toolkit:bbd9daf2ae17a26589b4f9de365a98896794c3d1", "git:cua-programmatic-toolkit:43439564b97a684a9a832891d7ab304a07e06547", "git:cua-programmatic-toolkit:bbcc7a058ff0642093a554ee9ba50866c4f54d2e", "git:cua-programmatic-toolkit:81cb608029e8bbf772f43e656cd281e2d37acfc1"]
---

# 前身 · [agent] Capture foreground process identity at desktop sample time 等 4 项

2026-09-24 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`tools`、`src/tests`、`src/scripts`。

## [agent] Capture foreground process identity at desktop sample time

2026-09-24T05:39+08:00 · `bbd9daf2ae17a26589b4f9de365a98896794c3d1`

源码或验证入口 `src/tests/fixtures/DesktopStateProbe.swift`、`tools/acceptance/README.md`、`tools/acceptance/desktop-monitor.mjs`、`tools/react_demo/tests/desktop-monitor.test.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bbd9daf2ae17a26589b4f9de365a98896794c3d1)

## [agent] Preserve explicit menu references and bound document rebinding

2026-09-24T10:09+08:00 · `43439564b97a684a9a832891d7ab304a07e06547`

源码或验证入口 `docs/computer-use-api.d.ts`、`src/tests/desktop-menus.ts`、`src/tests/desktop-app-selection.ts`、`src/tests/fixtures/MenuProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/43439564b97a684a9a832891d7ab304a07e06547)

## [agent] Match presentation text objects by semantic identity during acceptance

2026-09-24T11:14+08:00 · `bbcc7a058ff0642093a554ee9ba50866c4f54d2e`

源码或验证入口 `tools/acceptance/selected_artifacts.py`、`tools/acceptance/selected_artifacts_test.py`、`tools/acceptance/README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bbcc7a058ff0642093a554ee9ba50866c4f54d2e)

## [agent] Diagnose exact native process identity validation failures

2026-09-24T13:28+08:00 · `81cb608029e8bbf772f43e656cd281e2d37acfc1`

源码或验证入口 `src/backends/macos/Sources/BackgroundTarget.swift`、`src/backends/macos/Sources/NativeProcessIdentity.swift`、`src/backends/macos/Tests/NativeProcessIdentityTests.swift`、`docs/process-identity-diagnostics.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/81cb608029e8bbf772f43e656cd281e2d37acfc1)

[同月目录](INDEX.md)

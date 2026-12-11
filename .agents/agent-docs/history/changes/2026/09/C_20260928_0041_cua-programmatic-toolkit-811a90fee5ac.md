---
topics: ["window-observation", "agent-integration", "verification", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:811a90fee5ac1e9b32de21920e96b2a026cc503e", "git:cua-programmatic-toolkit:7629764e7d87b485ec3a7889b4838b46913a2410", "git:cua-programmatic-toolkit:41966289a2c70e5e0a709cbd45e96b0a86153160", "git:cua-programmatic-toolkit:008e0b83ae351b2f98c9838ef1ecabc92b11b994", "git:cua-programmatic-toolkit:b349263e03b6e96b9bad16c22d2b7ef058239d6a", "git:cua-programmatic-toolkit:c9ab7bd9a870b7068a9b7a43d47b6c32d69a7b8e", "git:cua-programmatic-toolkit:39f1f686f65eb7e92df7643b8960cb09616fd246"]
---

# [Windows] 前身 · [agent] Reuse observed native windows on explicit App selection 等 7 项

2026-09-28 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/tests`、`src/backends`、`src/client`、`tools`。

## [agent] Reuse observed native windows on explicit App selection

2026-09-28T00:41+08:00 · `811a90fee5ac1e9b32de21920e96b2a026cc503e`

源码或验证入口 `src/client/computer.ts`、`src/tests/feedback.test.ts`、`src/client/observation-store.ts`、`src/tests/window-scopes.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/811a90fee5ac1e9b32de21920e96b2a026cc503e)

## [agent] Record 30-app validation and remaining observation gaps

2026-09-28T00:44+08:00 · `7629764e7d87b485ec3a7889b4838b46913a2410`

源码或验证入口 `docs/general-availability-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7629764e7d87b485ec3a7889b4838b46913a2410)

## [agent] Distinguish reported menu state from prepared command availability

2026-09-28T01:04+08:00 · `41966289a2c70e5e0a709cbd45e96b0a86153160`

源码或验证入口 `src/observation/render.ts`、`src/tests/control-capabilities.test.ts`、`src/tests/fixtures/InactiveMenuProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/41966289a2c70e5e0a709cbd45e96b0a86153160)

## [agent] Resolve nested accessibility providers within observed windows

2026-09-28T02:57+08:00 · `008e0b83ae351b2f98c9838ef1ecabc92b11b994`

源码或验证入口 `src/backends/macos/Sources/ApplicationAccess.swift`、`docs/platform-release-acceptance.zh-CN.md`、`docs/nested-view-service-acceptance.zh-CN.md`、`docs/general-availability-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/008e0b83ae351b2f98c9838ef1ecabc92b11b994)

## [agent] Distinguish inline menu lists from active popup tracking

2026-09-28T03:41+08:00 · `b349263e03b6e96b9bad16c22d2b7ef058239d6a`

源码或验证入口 `src/tests/fixtures/ControlMenuKeyboardProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/backends/macos/Sources/NativeMenuSurfaces.swift`、`docs/general-availability-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b349263e03b6e96b9bad16c22d2b7ef058239d6a)

## [agent] Preserve desktop observations when windows change during capture

2026-09-28T03:59+08:00 · `c9ab7bd9a870b7068a9b7a43d47b6c32d69a7b8e`

源码或验证入口 `src/tests/fixtures/DesktopMotionProbe.swift`、`src/backends/macos/Sources/DesktopCapture.swift`、`docs/desktop-motion-acceptance.zh-CN.md`、`tools/acceptance/test-desktop-motion.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c9ab7bd9a870b7068a9b7a43d47b6c32d69a7b8e)

## [agent] Release abandoned SDK handles and screenshots in persistent sessions

2026-09-28T06:24+08:00 · `39f1f686f65eb7e92df7643b8960cb09616fd246`

源码或验证入口 `src/client/computer.ts`、`src/client/connection.ts`、`src/client/weak-value-map.ts`、`src/client/observation-store.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/39f1f686f65eb7e92df7643b8960cb09616fd246)

[同月目录](INDEX.md)

---
topics: ["input-routing", "window-observation", "agent-integration", "verification"]
sources: ["git:cua-programmatic-toolkit:48ad7999f0b40af761b114548d7ff2a5e17c5602", "git:cua-programmatic-toolkit:60f510768b7d32e1629b15ae45619f688669a211", "git:cua-programmatic-toolkit:6ef555fd01adb348f89b85e36f64d88fe9211930", "git:cua-programmatic-toolkit:8487aa89449e796da99d8d380263853237587196"]
---

# 前身 · [agent] Let successful clicks restore window key navigation after failed input 等 4 项

2026-09-28 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/tests`、`docs`、`src/backends`、`tools`、`skills`。

## [agent] Let successful clicks restore window key navigation after failed input

2026-09-28T04:27+08:00 · `48ad7999f0b40af761b114548d7ff2a5e17c5602`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/ForegroundAssistProbe.swift`、`skills/computer-use/SKILL.md`、`docs/computer-use-api.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/48ad7999f0b40af761b114548d7ff2a5e17c5602)

## [agent] Keep keyboard input bound across content-sized window changes

2026-09-28T05:51+08:00 · `60f510768b7d32e1629b15ae45619f688669a211`

源码或验证入口 `src/backends/macos/Sources/ScreenCapture.swift`、`src/tests/fixtures/NonstandardWindowProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/resizing-input-acceptance.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/60f510768b7d32e1629b15ae45619f688669a211)

## [control] Add native text-area click and paste regression coverage

2026-09-28T10:27+08:00 · `6ef555fd01adb348f89b85e36f64d88fe9211930`

源码或验证入口 `src/tests/desktop-text-area.ts`、`src/tests/fixtures/TextAreaClickProbe.swift`、`package.json`、`tools/acceptance/README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6ef555fd01adb348f89b85e36f64d88fe9211930)

## [control] Track baseline drag disconnect cleanup failure

2026-09-28T15:28+08:00 · `8487aa89449e796da99d8d380263853237587196`

源码或验证入口 `docs/status/known-issues.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8487aa89449e796da99d8d380263853237587196)

[同月目录](INDEX.md)

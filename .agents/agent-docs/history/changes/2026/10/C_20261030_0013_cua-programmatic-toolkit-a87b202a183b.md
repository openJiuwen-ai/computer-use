---
topics: ["target-binding", "verification", "window-observation", "performance"]
sources: ["git:cua-programmatic-toolkit:a87b202a183bee651f7fdc2fc90165ee35ca424b", "git:cua-programmatic-toolkit:cf6d1ea47d16dba7215bb1006da71a5d03fd37f5", "git:cua-programmatic-toolkit:ea04700dad52fa1fd263339e7f48fbbcb91b6051", "git:cua-programmatic-toolkit:94661399fafa18fa06dbc6a3066249d29a3a121b"]
---

# [macOS] 前身 · Avoid resampling replacement selection during receiver validation 等 4 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/research`、`tests`。

## Avoid resampling replacement selection during receiver validation

2026-10-30T00:13+08:00 · `a87b202a183bee651f7fdc2fc90165ee35ca424b`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Tests/Control/NativeReplacementTests.swift`。

## Seed original leaf in cached macOS menu refusal diagnostics

2026-10-30T00:24+08:00 · `cf6d1ea47d16dba7215bb1006da71a5d03fd37f5`

源码或验证入口 `src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuMembershipDiagnostics.swift`、`src/backends/macos/Tests/Windowing/NativeMenuMembershipDiagnosticsTests.swift`。

## Preserve qualified Gecko document identity across location changes

2026-10-30T04:44+08:00 · `ea04700dad52fa1fd263339e7f48fbbcb91b6051`

源码或验证入口 `src/backends/macos/Sources/Objects/ElementIdentity.swift`、`src/backends/macos/Sources/Read/NativeFactCollector.swift`、`src/backends/macos/Sources/Objects/ApplicationElements.swift`、`src/backends/macos/Sources/Objects/GeckoDocumentContract.swift` 等。

## Preserve qualified Gecko document identity across location changes

2026-10-30T04:56+08:00 · `94661399fafa18fa06dbc6a3066249d29a3a121b`

源码或验证入口 `src/backends/macos/Sources/Objects/ElementIdentity.swift`、`src/backends/macos/Sources/Read/NativeFactCollector.swift`、`src/backends/macos/Sources/Objects/ApplicationElements.swift`、`src/backends/macos/Sources/Objects/GeckoDocumentContract.swift` 等。

[同月目录](INDEX.md)

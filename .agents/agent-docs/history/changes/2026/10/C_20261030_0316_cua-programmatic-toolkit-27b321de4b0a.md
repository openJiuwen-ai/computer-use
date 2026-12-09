---
topics: ["input-routing", "performance"]
sources: ["git:cua-programmatic-toolkit:27b321de4b0a98c0188633a79a7f9222bb61c7cd", "git:cua-programmatic-toolkit:c1ef4e1258e7e1de39ddfa62be62d9289d51296f", "git:cua-programmatic-toolkit:7067f52786e3a3ad863642b7906d6624afad10ca", "git:cua-programmatic-toolkit:0d0def297a223e70575dc243b91b9288c74136df", "git:cua-programmatic-toolkit:f5616cafb6c3b3487da78cb8609e2768b43f06f3", "git:cua-programmatic-toolkit:2b43dbac5d8c7d6a974796c5e589c69ab943fdfa", "git:cua-programmatic-toolkit:8137d9cfa370096ddeb49b2701bfc220d2308906"]
---

# [macOS] 前身 · macos: preserve independent desktop keyboard owner evidence 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/native`、`tests/fixtures`、`tests/integration`、`tests`。

## macos: preserve independent desktop keyboard owner evidence

2026-10-30T03:16+08:00 · `27b321de4b0a98c0188633a79a7f9222bb61c7cd`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Control/NativeDesktopUnit.swift`、`src/backends/macos/Sources/Capture/DesktopInputEvidence.swift`、`src/backends/macos/Sources/Capture/DesktopKeyboardEvidence.swift` 等。

## macos: prefer proven ready mouse clicks without excluding actions

2026-10-30T03:48+08:00 · `c1ef4e1258e7e1de39ddfa62be62d9289d51296f`

源码或验证入口 `src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/selection/candidates.py` 等。

## macos: prefer proven ready mouse clicks without excluding actions

2026-10-30T04:04+08:00 · `7067f52786e3a3ad863642b7906d6624afad10ca`

源码或验证入口 `src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/selection/candidates.py` 等。

## Negotiate optional native click preference metadata

2026-10-30T04:25+08:00 · `0d0def297a223e70575dc243b91b9288c74136df`

源码或验证入口 `src/native/transport.py`、`src/protocol/execution.py`、`src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift` 等。

## Negotiate optional native click preference metadata

2026-10-30T04:32+08:00 · `f5616cafb6c3b3487da78cb8609e2768b43f06f3`

源码或验证入口 `src/native/transport.py`、`src/protocol/execution.py`、`src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift` 等。

## [macos] Trace cached readiness for native pointer clicks

2026-10-30T05:19+08:00 · `2b43dbac5d8c7d6a974796c5e589c69ab943fdfa`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Runtime/test_pointer_cached_diagnostics.py`。

## [macos] Trace cached readiness for native pointer clicks

2026-10-30T05:20+08:00 · `8137d9cfa370096ddeb49b2701bfc220d2308906`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Runtime/test_pointer_cached_diagnostics.py`。

[同月目录](INDEX.md)

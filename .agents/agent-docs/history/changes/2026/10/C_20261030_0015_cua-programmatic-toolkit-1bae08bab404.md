---
topics: ["window-observation", "performance"]
sources: ["git:cua-programmatic-toolkit:1bae08bab404a1fd189a9457236dbdf48d6f5cbc", "git:cua-programmatic-toolkit:306fbad9079eabcb654cea826f3a84d89f21c96a", "git:cua-programmatic-toolkit:7aa3d112ad28ad50917b4c7f4113f7ea97ce5fbb", "git:cua-programmatic-toolkit:4115c2ddefb188342d587952774edccc0eba4cb4", "git:cua-programmatic-toolkit:6f3178c7fb494939f9810bacf843a28f37a0bcb6", "git:cua-programmatic-toolkit:089f06329e595fd86b29f2a04671224bc514b908", "git:cua-programmatic-toolkit:888c38914d61109bbebed0a4141fbae1f320e891"]
---

# [macOS] 前身 · macos: diagnose cached desktop capture census changes 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests`、`docs/guides`、`docs/research`。

## macos: diagnose cached desktop capture census changes

2026-10-30T00:15+08:00 · `1bae08bab404a1fd189a9457236dbdf48d6f5cbc`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Capture/DesktopCaptureDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Capture/DesktopCaptureDiagnosticsTests.swift` 等。

## Project fresh input window boundaries before control discovery

2026-10-30T00:31+08:00 · `306fbad9079eabcb654cea826f3a84d89f21c96a`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Windowing/AppSelections.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryAPI.swift`、`src/backends/macos/Sources/Runtime/NativeDesktopState.swift` 等。

## Preserve modal ancestry uncertainty in input rediscovery

2026-10-30T00:50+08:00 · `7aa3d112ad28ad50917b4c7f4113f7ea97ce5fbb`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Tests/Read/NativeInputWindowScopeTests.swift`、`src/backends/macos/Tests/Runtime/test_input_boundary_projection.py`。

## macos: retain desktop window identities in input census

2026-10-30T01:39+08:00 · `4115c2ddefb188342d587952774edccc0eba4cb4`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Capture/DesktopInputEvidence.swift`、`src/backends/macos/Tests/Control/NativeDesktopEvidenceTests.swift`、`docs/research/control/desktop-input-evidence-2026-10-30.zh-CN.md`。

## Revalidate known CG modal identities in input boundary

2026-10-30T02:17+08:00 · `6f3178c7fb494939f9810bacf843a28f37a0bcb6`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Windowing/WindowServerInfo.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Objects/NativeApplicationAccess.swift` 等。

## diagnostics: attribute existing native window queries by root and getter

2026-10-30T02:19+08:00 · `089f06329e595fd86b29f2a04671224bc514b908`

源码或验证入口 `src/backends/macos/Sources/Windowing/WindowGeometry.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`tests/run_macos.py` 等。

## Preserve modal ancestry uncertainty in input rediscovery

2026-10-30T02:19+08:00 · `888c38914d61109bbebed0a4141fbae1f320e891`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Tests/Read/NativeInputWindowScopeTests.swift`、`src/backends/macos/Tests/Runtime/test_input_boundary_projection.py`。

[同月目录](INDEX.md)

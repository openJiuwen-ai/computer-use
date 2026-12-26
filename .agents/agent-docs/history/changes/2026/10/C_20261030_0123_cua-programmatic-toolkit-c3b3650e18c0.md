---
topics: ["verification"]
sources: ["git:cua-programmatic-toolkit:c3b3650e18c0de8310dd3e1c882f6a004a10290d", "git:cua-programmatic-toolkit:33b9db04dab03c2e7a19b496a654881447efac2b", "git:cua-programmatic-toolkit:fb5dfccca25b24346b30b04571f4f57def39ac05", "git:cua-programmatic-toolkit:25d14f16a3dba7bce54dc249793c1d3ca1107e4a"]
---

# [macOS] 前身 · tests: add an isolated desktop input first-effect fixture 等 4 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`tests/integration`、`tests`。

## tests: add an isolated desktop input first-effect fixture

2026-10-30T01:23+08:00 · `c3b3650e18c0de8310dd3e1c882f6a004a10290d`

源码或验证入口 `tests/fixtures/DesktopInputEvidenceProbe.swift`、`tests/integration/sdk/test_desktop_input_evidence_harness.py`、`src/backends/macos/Tests/Acceptance/DesktopInputEvidenceAcceptance.py`。

## tests: add an isolated desktop input first-effect fixture

2026-10-30T03:16+08:00 · `33b9db04dab03c2e7a19b496a654881447efac2b`

源码或验证入口 `tests/fixtures/DesktopInputEvidenceProbe.swift`、`tests/integration/sdk/test_desktop_input_evidence_harness.py`、`src/backends/macos/Tests/Acceptance/DesktopInputEvidenceAcceptance.py`。

## test(macos): expose desktop availability guard facts

2026-10-30T06:02+08:00 · `fb5dfccca25b24346b30b04571f4f57def39ac05`

Keep legacy admission while adding typed session/query ports and red regressions at both production guard entry points. Fix only diagnostic OnConsole key decoding; behavior policy remains pending review.

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/BackgroundTarget.swift`、`src/backends/macos/Sources/Control/NativeInputSourceAccess.swift`、`src/backends/macos/Sources/Control/NativeDesktopAvailability.swift` 等。

## test(macos): defer covered-key fixture launch arrangement

2026-10-30T19:05+08:00 · `25d14f16a3dba7bce54dc249793c1d3ca1107e4a`

源码或验证入口 `tests/fixtures/NonKeyCoordinateProbe.md`、`tests/fixtures/NonKeyCoordinateProbe.swift`。

[同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:6c2a8f0ad9f3795cd378330c4ed71a08ac8863d4", "git:cua-programmatic-toolkit:682c266f8531d9a22d2a79842bb5aa872ee6a1eb", "git:cua-programmatic-toolkit:32de07af03a6a3a4a94586c0e0e4f896cfdc4b9f", "git:cua-programmatic-toolkit:51f981b6d07767e7eeb72de3ce712808d4cbbbac", "git:cua-programmatic-toolkit:904be44880f97decc2c3246253bdba3c4ea543e5", "git:cua-programmatic-toolkit:d363bba3df19d508bdf372a56864cadc9ad85266", "git:cua-programmatic-toolkit:503564dbe7198dc2f1c872de745ea96a3ced089d"]
---

# 前身 · diagnostics(macos): preserve replacement selection read evidence 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/interaction`、`src/backends`、`tests/sdk`、`docs/research`、`tests`。

## diagnostics(macos): preserve replacement selection read evidence

2026-10-30T18:52+08:00 · `6c2a8f0ad9f3795cd378330c4ed71a08ac8863d4`

源码或验证入口 `src/backends/macos/Sources/Objects/AXRead.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementDiagnostics.swift` 等。

## Preserve action scopes and constrained observation evidence

2026-10-30T19:13+08:00 · `682c266f8531d9a22d2a79842bb5aa872ee6a1eb`

Keep the last menu disclosure scope through ancestor elision; compare delivered action records instead of detail catalogues and native ordinals.

源码或验证入口 `src/interaction/read/facts/index.py`、`src/interaction/read/facts/decisions.py`、`src/interaction/read/presentation/compact.py`、`src/interaction/read/presentation/preparation.py` 等。

## Preserve action scopes and constrained observation evidence

2026-10-30T19:15+08:00 · `32de07af03a6a3a4a94586c0e0e4f896cfdc4b9f`

Keep the last menu disclosure scope through ancestor elision; compare delivered action records instead of detail catalogues and native ordinals.

源码或验证入口 `src/interaction/read/facts/index.py`、`src/interaction/read/facts/decisions.py`、`src/interaction/read/presentation/compact.py`、`src/interaction/read/presentation/preparation.py` 等。

## Preserve action scopes and constrained observation evidence

2026-10-30T19:19+08:00 · `51f981b6d07767e7eeb72de3ce712808d4cbbbac`

Keep the last menu disclosure scope through ancestor elision; compare delivered action records instead of detail catalogues and native ordinals.

源码或验证入口 `src/interaction/read/facts/index.py`、`src/interaction/read/facts/decisions.py`、`src/interaction/read/presentation/compact.py`、`src/interaction/read/presentation/preparation.py` 等。

## Preserve decision facts in default observations

2026-10-30T19:19+08:00 · `904be44880f97decc2c3246253bdba3c4ea543e5`

源码或验证入口 `src/interaction/read/facts/decisions.py`、`src/interaction/read/facts/normalize.py`、`src/interaction/read/presentation/policy.py`、`src/interaction/read/presentation/compact.py` 等。

## Preserve primary AXWindows diagnostic read outcomes

2026-10-30T20:14+08:00 · `d363bba3df19d508bdf372a56864cadc9ad85266`

源码或验证入口 `src/backends/macos/Sources/Read/NativeWindowQueryAPI.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`src/backends/macos/Tests/Runtime/test_window_query_timing.py` 等。

## Allow explicit AX selection writability queries

2026-10-30T20:14+08:00 · `503564dbe7198dc2f1c872de745ea96a3ced089d`

源码或验证入口 `src/backends/macos/Sources/Read/AXAttributeProfile.swift`、`src/backends/macos/Sources/Read/NativeFactCollector.swift`、`tests/run_macos.py`、`tests/sdk/protocol/test_observation_adapters.py` 等。

[同月目录](INDEX.md)

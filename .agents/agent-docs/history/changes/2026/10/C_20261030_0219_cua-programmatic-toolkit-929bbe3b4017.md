---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:929bbe3b4017aef63688879867d14dc5fc0b7bf6", "git:cua-programmatic-toolkit:96b51a3dfbe7852b12c75ba3b7c1b136f8b5ffa0", "git:cua-programmatic-toolkit:b2261aa9282f40da4175ccea69f7e0bd158a99c4", "git:cua-programmatic-toolkit:3c8de234faf244f62b256f4437289997b447df02", "git:cua-programmatic-toolkit:70ad6fb2f61163849f59274abd89c78b82789660", "git:cua-programmatic-toolkit:cd86db88fd7c493e6f1cd389190648d4884bd8fc", "git:cua-programmatic-toolkit:6b7a0905d5c6682b04a88381ba5829133d883f61"]
---

# [macOS] 前身 · Revalidate known CG modal identities in input boundary 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/sdk`、`tests`、`docs/api`。

## Revalidate known CG modal identities in input boundary

2026-10-30T02:19+08:00 · `929bbe3b4017aef63688879867d14dc5fc0b7bf6`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Windowing/WindowServerInfo.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Objects/NativeApplicationAccess.swift` 等。

## Project fresh input window boundaries before control discovery

2026-10-30T02:19+08:00 · `96b51a3dfbe7852b12c75ba3b7c1b136f8b5ffa0`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Windowing/AppSelections.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryAPI.swift`、`src/backends/macos/Sources/Runtime/NativeDesktopState.swift` 等。

## Respect proven native modal ownership across documents

2026-10-30T02:59+08:00 · `b2261aa9282f40da4175ccea69f7e0bd158a99c4`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Tests/Read/NativeInputWindowScopeTests.swift`、`src/backends/macos/Tests/Runtime/test_input_boundary_projection.py`。

## Respect proven native modal ownership across documents

2026-10-30T03:08+08:00 · `3c8de234faf244f62b256f4437289997b447df02`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Tests/Read/NativeInputWindowScopeTests.swift`、`src/backends/macos/Tests/Runtime/test_input_boundary_projection.py`。

## macos: retain desktop window identities in input census

2026-10-30T03:16+08:00 · `70ad6fb2f61163849f59274abd89c78b82789660`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Capture/DesktopInputEvidence.swift`、`src/backends/macos/Tests/Control/NativeDesktopEvidenceTests.swift`、`docs/research/control/desktop-input-evidence-2026-10-30.zh-CN.md`。

## Preserve visual directory intent throughout App image reads

2026-10-30T06:38+08:00 · `cd86db88fd7c493e6f1cd389190648d4884bd8fc`

源码或验证入口 `src/protocol/execution.py`、`src/interaction/read/app.py`、`src/native/query/directory.py`、`src/interaction/read/pipeline.py` 等。

## Keep image reads within visual window discovery

2026-10-30T06:49+08:00 · `6b7a0905d5c6682b04a88381ba5829133d883f61`

源码或验证入口 `src/protocol/execution.py`、`src/interaction/read/app.py`、`src/native/query/directory.py`、`src/interaction/read/pipeline.py` 等。

[同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:400ddfc6cf91768a2e45b0445f7691a475427de1", "git:cua-programmatic-toolkit:ba21c87702bedab9cf63d08a64b05f7028ecaf19", "git:cua-programmatic-toolkit:48314d075ec090213aeba18768e14df841876ec2", "git:cua-programmatic-toolkit:c646ef8eb931269aab447433855162d7bda19478", "git:cua-programmatic-toolkit:dfe33e879af437b0dd9952ddc826515284e30f81", "git:cua-programmatic-toolkit:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] 前身 · [read] Preserve virtualized AX facts and pending siblings 等 6 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`tests`、`src/computer_use`、`tools`、`tests/fixtures`。

## [read] Preserve virtualized AX facts and pending siblings

2026-10-16T09:58+08:00 · `400ddfc6cf91768a2e45b0445f7691a475427de1`

源码或验证入口 `tools/acceptance/v5-wide-read.py`、`tools/acceptance/v5-virtualized-read.py`、`backends/macos/Sources/Read/NativeFactCollector.swift`、`tests/fixtures/WideReadProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/400ddfc6cf91768a2e45b0445f7691a475427de1)

## [control] Resolve input to nested standalone modal windows

2026-10-16T12:04+08:00 · `ba21c87702bedab9cf63d08a64b05f7028ecaf19`

源码或验证入口 `tools/acceptance/v5-modal-stack.py`、`backends/macos/Sources/Read/NativeDirectory.swift`、`backends/macos/Sources/Runtime/NativeExecution.swift`、`backends/macos/Sources/Shared/NativeWindowBoundary.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ba21c87702bedab9cf63d08a64b05f7028ecaf19)

## [read] Preserve native application names for unambiguous selection

2026-10-16T15:16+08:00 · `48314d075ec090213aeba18768e14df841876ec2`

源码或验证入口 `tools/acceptance/v5-native-launch.py`、`src/computer_use/protocol/directory.py`、`src/computer_use/observation/directory.py`、`backends/macos/Sources/Read/ApplicationCatalog.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/48314d075ec090213aeba18768e14df841876ec2)

## [read] Preserve native parent relationships for attached windows

2026-10-16T15:48+08:00 · `c646ef8eb931269aab447433855162d7bda19478`

源码或验证入口 `tools/acceptance/v5-native-window-parents.py`、`backends/macos/Sources/Read/NativeDirectory.swift`、`backends/macos/Sources/Shared/NativeWindows.swift`、`backends/macos/Sources/Read/NativeWindowParents.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c646ef8eb931269aab447433855162d7bda19478)

## [read] Resume App queries after observed modal windows close

2026-10-16T16:15+08:00 · `dfe33e879af437b0dd9952ddc826515284e30f81`

源码或验证入口 `src/computer_use/client/native.py`、`src/computer_use/client/window_context.py`、`tools/acceptance/v5-native-query-context.py`、`tests/test_app_context.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/dfe33e879af437b0dd9952ddc826515284e30f81)

## [read] [control] Harden Windows reading, input and visual feedback

2026-10-16T16:49+08:00 · `9133f9270670e86e7d4e5df0f69547b68e7c81c8`

Separate document bodies from native values and add reading order, object
positions, caret, heading, landmark and description semantics. Interleave

源码或验证入口 `backends/windows/Driver.cs`、`backends/windows/Native.cs`、`backends/windows/Program.cs`、`backends/windows/NativeRead.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9133f9270670e86e7d4e5df0f69547b68e7c81c8)

[同月目录](INDEX.md)

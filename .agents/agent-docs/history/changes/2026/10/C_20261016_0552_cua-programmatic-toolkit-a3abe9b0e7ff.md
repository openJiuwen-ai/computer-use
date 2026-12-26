---
topics: ["target-binding", "verification", "input-routing"]
sources: ["git:cua-programmatic-toolkit:a3abe9b0e7ff14a1a1691c9022bb7306f856dcd5", "git:cua-programmatic-toolkit:35a309ab5c4239fcc2363718d14be684c3cc23ee"]
---

# 前身 · [control] Document Numbers editor identity invalidation 等 2 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`docs/status`、`docs/archive`、`docs/design`、`tools`。

## [control] Document Numbers editor identity invalidation

2026-10-16T05:52+08:00 · `a3abe9b0e7ff14a1a1691c9022bb7306f856dcd5`

源码或验证入口 `docs/status/known-issues.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a3abe9b0e7ff14a1a1691c9022bb7306f856dcd5)

## [control] Preserve deadline and identity failures during keyboard readiness

2026-10-16T12:40+08:00 · `35a309ab5c4239fcc2363718d14be684c3cc23ee`

Distinguish unavailable input routes from cancellation, expired requests, stale targets and desktop policy errors. Report an expired task as a deadline failure while preserving partial-dispatch evidence and no-replay rules.
Validate native failure classification, natural timeout recovery, explicit cancellation and the 1,500-character input chain on macOS. Record the unchanged long-text throughput limit and withdraw the unproven catalogue optimization.

源码或验证入口 `tools/acceptance/v5-host-cancel.py`、`backends/macos/Sources/Shared/NativeReadiness.swift`、`backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`backends/macos/Sources/Runtime/NativeExecutionReceipt.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/35a309ab5c4239fcc2363718d14be684c3cc23ee)

[同月目录](INDEX.md)

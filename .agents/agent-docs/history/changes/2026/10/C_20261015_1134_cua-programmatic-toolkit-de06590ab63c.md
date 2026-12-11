---
topics: ["window-observation", "verification", "architecture", "documentation"]
sources: ["git:cua-programmatic-toolkit:de06590ab63c55267dc207e34e41ec11ba250096", "git:cua-programmatic-toolkit:dbbc5d9621c7a38ff7c7d7bfab93c0184141283f", "git:cua-programmatic-toolkit:53eea41b8f42428d8b2bf3548056f883aca3d9d2", "git:cua-programmatic-toolkit:8ba973fda9beb1ebd58284c15c21cbe819bfa077", "git:cua-programmatic-toolkit:7d49d75290b243cfaecff43ebbefb69d1d72b40f", "git:cua-programmatic-toolkit:dc6a91769dc61ef046a94b3bfcaa98aeff6756b9", "git:cua-programmatic-toolkit:307d4eae2f35b4e4c5d1370d2eb1c478ed265786"]
---

# 前身 · [read] [control] Remove obsolete native code and legacy driver fixtures 等 7 项

2026-10-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`tests/fixtures`、`docs/guides`、`docs/archive`、`docs/design`。

## [read] [control] Remove obsolete native code and legacy driver fixtures

2026-10-15T11:34+08:00 · `de06590ab63c55267dc207e34e41ec11ba250096`

Delete unused tree DTOs, capability helpers, window overview code and old
input helpers while retaining live identity and capture boundary checks.

源码或验证入口 `setup.py`、`src/computer_use/react_demo/preview.py`、`backends/macos/Sources/Shared/Failure.swift`、`backends/macos/Sources/Read/NativeCapture.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/de06590ab63c55267dc207e34e41ec11ba250096)

## [read] [control] Consolidate native execution contracts and capture helpers

2026-10-15T11:34+08:00 · `dbbc5d9621c7a38ff7c7d7bfab93c0184141283f`

Share strict target decoding, execution receipts, preparation failures,
input-unit declarations, PNG encoding and observation lifecycle handling.

源码或验证入口 `backends/macos/Sources/Shared/Failure.swift`、`backends/macos/Sources/Read/CapturedImage.swift`、`backends/macos/Sources/Read/WindowCapture.swift`、`backends/macos/Sources/Read/DesktopCapture.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/dbbc5d9621c7a38ff7c7d7bfab93c0184141283f)

## [read] [control] Retire legacy fixtures and consolidate documentation

2026-10-15T14:56+08:00 · `53eea41b8f42428d8b2bf3548056f883aca3d9d2`

Remove retired Linux fixtures, source reference annotations and THIRD_PARTY_NOTICES. Centralize README content and development documentation under docs, update links and example installation instructions, and keep runtime Skills focused on supported…

源码或验证入口 `src/computer_use/scripts/native.py`、`backends/linux/tests/test_runtime.py`、`backends/windows/CaptureWorker/Program.cs`、`backends/windows/NativeWindowDiscovery.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/53eea41b8f42428d8b2bf3548056f883aca3d9d2)

## [read] Preserve element references across observations

2026-10-15T20:29+08:00 · `8ba973fda9beb1ebd58284c15c21cbe819bfa077`

Allocate non-recycling display numbers per native session and UI scope.
Retain bounded published bindings across full, menu, subtree and page reads.

源码或验证入口 `src/computer_use/client/native.py`、`src/computer_use/observation/app.py`、`src/computer_use/observation/numbering.py`、`src/computer_use/observation/native_facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8ba973fda9beb1ebd58284c15c21cbe819bfa077)

## [read] Recover first captures after transient window geometry changes

2026-10-15T20:53+08:00 · `7d49d75290b243cfaecff43ebbefb69d1d72b40f`

源码或验证入口 `src/computer_use/observation/app.py`、`tests/test_app_observation.py`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7d49d75290b243cfaecff43ebbefb69d1d72b40f)

## [read] Check stable references in presentation acceptance

2026-10-15T21:48+08:00 · `dc6a91769dc61ef046a94b3bfcaa98aeff6756b9`

Remove per-observation zero-based numbering assumptions and probe absorbed captions through their original references. Calculator and Finder live capture passed across the same session, including caption reference 581 after a subtree read.

源码或验证入口 `tools/acceptance/v5-full-presentation.py`、`docs/guides/acceptance-tools.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/dc6a91769dc61ef046a94b3bfcaa98aeff6756b9)

## [control] Scope window discovery during input validation

2026-10-15T23:06+08:00 · `307d4eae2f35b4e4c5d1370d2eb1c478ed265786`

Skip deep content scans outside a confirmed working root while retaining live
window, focus and sheet discovery. Fall back to full discovery when the root

源码或验证入口 `tools/acceptance/v5-nested-modal.py`、`tools/acceptance/v5-interaction-surfaces.py`、`backends/macos/Sources/Read/NativeDirectory.swift`、`backends/macos/Sources/Runtime/NativeExecution.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/307d4eae2f35b4e4c5d1370d2eb1c478ed265786)

[同月目录](INDEX.md)

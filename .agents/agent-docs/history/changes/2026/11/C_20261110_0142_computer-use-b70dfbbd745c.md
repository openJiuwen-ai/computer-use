---
topics: ["window-observation", "build-runtime"]
sources: ["git:computer-use:b70dfbbd745c040606dbd73b404b28956b661752", "git:computer-use:54e11f9029e0eda80a2d46ad250ac653c40995a5", "git:computer-use:959e81b6c3b1aeff64270c0f833c20b129e6af01", "git:computer-use:26da6e23a353a1ffcee46be4b0f5a56c4c479f57", "git:computer-use:88f5b8be522de45685c12350f3a38d1865b4e27a", "git:computer-use:f9d3cd09e323e939e5417db94f66cc2731c851fb", "git:computer-use:29932577ac7b70c3bf77c6b415e03bd66efd3acf"]
---

# [macOS] SDK · perf(macos): reuse bounded relation read fragments 等 7 项

2026-11-10 的个人仓分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `os_adapter/macos`、`native/typed-validator`、`computer_use_engine/protocol`、`tests/native`、`tests/unit_tests`。

## perf(macos): reuse bounded relation read fragments

2026-11-10T01:42+08:00 · `b70dfbbd745c040606dbd73b404b28956b661752`

Share byte-identical issue-free relation reads using the original metadata IDs and slot order. Bound publication templates and clear encoder fragments at the frame boundary.

源码或验证入口 `os_adapter/macos/Sources/Read/NativeReadMetadataPool.swift`、`os_adapter/macos/Sources/Runtime/NativeObservationJSON.swift`、`os_adapter/macos/Sources/Read/NativeObservationEncoding.swift`、`tests/native/macos/Read/NativeObservationFrameTests.swift`。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/b70dfbbd745c040606dbd73b404b28956b661752)

## perf(macos): reuse bounded field read issue fragments

2026-11-10T02:05+08:00 · `54e11f9029e0eda80a2d46ad250ac653c40995a5`

Retain exact first-occurrence metadata references and share only bounded field failures. Keep generic reads, batch evidence order, and CUS2 fragment identity unchanged.
Verified V1 and CUS2 bytes on paired frozen input, native metadata and frame suites, and signed Release protocol negotiation.

源码或验证入口 `os_adapter/macos/Sources/Read/NativeReadMetadataPool.swift`、`os_adapter/macos/Sources/Runtime/NativeObservationJSON.swift`、`os_adapter/macos/Sources/Read/NativeObservationEncoding.swift`、`tests/native/macos/Read/NativeObservationFrameTests.swift` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/54e11f9029e0eda80a2d46ad250ac653c40995a5)

## perf(read): reuse bounded segmented query read proofs

2026-11-10T02:06+08:00 · `959e81b6c3b1aeff64270c0f833c20b129e6af01`

Reuse request-owned read details and failure evidence only after stock admission. Debit the exact budget on each use and preserve the original sequential path under a low budget. Keep non-query reads and diagnostic bytes independent.

源码或验证入口 `computer_use_engine/protocol/observation/adapters/segmented.py`、`tests/unit_tests/test_segmented_observation.py`。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/959e81b6c3b1aeff64270c0f833c20b129e6af01)

## perf(macos): specialize common observation issue keys

2026-11-10T02:24+08:00 · `26da6e23a353a1ffcee46be4b0f5a56c4c479f57`

Represent complete status and wrapped batch key shapes without constructing nested structural keys. Preserve Foundation scalar kinds, first spelling, and general structural fallback.
Verified exact V1/CUS2 frames, native regressions, frozen MCP replays and a signed Release handshake.

源码或验证入口 `os_adapter/macos/Sources/Read/NativeReadMetadataPool.swift`、`tests/native/macos/Read/NativeReadMetadataPoolTests.swift`。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/26da6e23a353a1ffcee46be4b0f5a56c4c479f57)

## perf(read): negotiate a dense macOS observation frame

2026-11-10T03:10+08:00 · `88f5b8be522de45685c12350f3a38d1865b4e27a`

Keep legacy handshake and collection semantics. An optional versioned Rust extension proves the property tape, preserves the exact diagnostic body and delegates legacy fallback and semantic validation at their existing boundaries.
Verify both signed-driver handshake routes, typed and legacy installation, byte-identical full MCP replay, and six cancellation and recovery boundaries.

源码或验证入口 `setup.py`、`native/typed-validator/src/lib.rs`、`native/typed-validator/src/dense.rs`、`native/typed-validator/src/json_cell.rs` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/88f5b8be522de45685c12350f3a38d1865b4e27a)

## perf(read): release temporary presentation graphs before indexing

2026-11-10T04:04+08:00 · `f9d3cd09e323e939e5417db94f66cc2731c851fb`

End branch-local projection ownership after each prepared root. Keep only native evidence and aliases for deferred details, retaining the existing formatting point. Verify lifetime regressions, ordered SDK/MCP replays and the full Python suite.

源码或验证入口 `computer_use_engine/interaction/read/presentation/details.py`、`computer_use_engine/interaction/read/presentation/pipeline.py`、`computer_use_engine/interaction/read/presentation/passes/assemble_rendered_part.py`、`tests/unit_tests/test_presentation_ownership_release.py`。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/f9d3cd09e323e939e5417db94f66cc2731c851fb)

## perf(read): negotiate bounded pooled dense observations

2026-11-10T04:22+08:00 · `29932577ac7b70c3bf77c6b415e03bd66efd3acf`

Pool identical lexical values in the negotiated macOS frame while preserving old admission and fallback. Bound Swift probe work, keep legacy magic failures, and reuse the original occurrence-budgeted Python admission.

源码或验证入口 `native/typed-validator/src/lib.rs`、`native/typed-validator/src/dense.rs`、`computer_use_engine/native/connection.py`、`os_adapter/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/29932577ac7b70c3bf77c6b415e03bd66efd3acf)

[同月目录](INDEX.md)

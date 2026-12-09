---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:e169134b7d3c317b1f3c1c97b4233a97f40db2c8", "git:cua-programmatic-toolkit:b7fca074b2695d299444153069cc38d680c5f8ad", "git:cua-programmatic-toolkit:92cbcd1d462e9ac839cc233342e7d53578ebf508", "git:cua-programmatic-toolkit:940738fd52ddb05099bceaaa386b8d8d38f45456"]
---

# [macOS] 前身 · [read] Assemble large native response frames incrementally 等 4 项

2026-10-28 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tools`、`src/backends`、`src/protocol`、`src/native`、`tests/sdk`。

## [read] Assemble large native response frames incrementally

2026-10-28T10:02+08:00 · `e169134b7d3c317b1f3c1c97b4233a97f40db2c8`

Retain incoming bytes in a mutable buffer and scan only new chunks until a line terminator arrives. Preserve frame limits and cancellation behavior, with regressions for split, coalesced and oversized responses.

源码或验证入口 `src/native/connection.py`、`tests/sdk/native/test_connection_framing.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e169134b7d3c317b1f3c1c97b4233a97f40db2c8)

## [read] Capture parameterized macOS text with native provenance

2026-10-28T10:03+08:00 · `b7fca074b2695d299444153069cc38d680c5f8ad`

Negotiate bounded AXStringForRange captures independently from control values, preserving read statuses, diagnostic catalogue fields and field provenance in the cross-platform observation adapters.

源码或验证入口 `src/native/port.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/protocol/observation/codec.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b7fca074b2695d299444153069cc38d680c5f8ad)

## [read] Add geometric presentation and source-preservation audit tools

2026-10-28T10:09+08:00 · `92cbcd1d462e9ac839cc233342e7d53578ebf508`

Provide frozen replay, Codex parity/coverage comparison, geometry invariance, display conservation and discoverability audits. Include an independent native layout fixture and audit regressions for repeatable cross-application acceptance.

源码或验证入口 `tools/acceptance/spatial-compare.py`、`tools/acceptance/codex-parity-audit.py`、`tools/acceptance/frozen-parity-audit.py`、`tools/acceptance/codex-coverage-audit.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/92cbcd1d462e9ac839cc233342e7d53578ebf508)

## [read] Select confirmed App roots despite attached traversal gaps

2026-10-28T17:04+08:00 · `940738fd52ddb05099bceaaa386b8d8d38f45456`

源码或验证入口 `src/interaction/query/instances/scope.py`、`src/interaction/query/instances/membership.py`、`tests/sdk/interaction/query/test_instance_root_selection.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/940738fd52ddb05099bceaaa386b8d8d38f45456)

[同月目录](INDEX.md)

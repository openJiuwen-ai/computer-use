---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:e20700f460030e7c7661a48215565c0c9c4765bb", "git:cua-programmatic-toolkit:9afcc2ed2c9917e719981bb0d1e73394d9757b85", "git:cua-programmatic-toolkit:75c4faf727ebe7422f16af486633af6e41ba4369"]
---

# [Windows] 前身 · [merge] Integrate main screenshot coordinate delivery fix 等 3 项

2026-10-28 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/backends`、`tests/sdk`、`docs/archive`、`src/interaction`。

## [merge] Integrate main screenshot coordinate delivery fix

2026-10-28T10:12+08:00 · `e20700f460030e7c7661a48215565c0c9c4765bb`

Preserve main's 916bed70 commit alongside the seven grouped worktree commits. Post-merge MCP regressions (36 tests), native checks and repository contracts pass; the recorded full-suite baseline and documentation failures remain open.

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e20700f460030e7c7661a48215565c0c9c4765bb)

## [windows] Integrate input reliability and native observation fixes

2026-10-28T11:42+08:00 · `9afcc2ed2c9917e719981bb0d1e73394d9757b85`

源码或验证入口 `src/native/semantics.py`、`src/protocol/records.py`、`src/interaction/write/ui/pipeline.py`、`src/interaction/write/ui/membership.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9afcc2ed2c9917e719981bb0d1e73394d9757b85)

## [read] Fix empty-cell packing and reconcile reviewed snapshots

2026-10-28T16:04+08:00 · `75c4faf727ebe7422f16af486633af6e41ba4369`

Preserve known-empty selection facts and references while restoring table compaction. Add 22 behavior tests and a snapshot integrity test; record decisions for all 89 historical mismatches.
Validation: 4011 tests, 3923 passed and 88 existing skips; documentation and architecture checks passed.

源码或验证入口 `src/interaction/read/presentation/rendering/layout/empty_values.py`、`tests/baseline.py`、`tests/display_documents.py`、`tests/baselines/manifest.json` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/75c4faf727ebe7422f16af486633af6e41ba4369)

[同月目录](INDEX.md)

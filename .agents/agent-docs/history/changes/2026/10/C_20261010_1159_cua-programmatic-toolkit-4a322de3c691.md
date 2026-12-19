---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:4a322de3c69122e669a2c14192faddbf7b77656f", "git:cua-programmatic-toolkit:acb5420ca8106957cf8294de5507491630290675", "git:cua-programmatic-toolkit:9ee7a62290ae294991ce576ee9200d2386ec84a8", "git:cua-programmatic-toolkit:9e449d30d01321fd93fa9cfc482fa018b822f92e", "git:cua-programmatic-toolkit:37b75e1f2ec07389257d98261f8dcb05b1f35741", "git:cua-programmatic-toolkit:a64172c6deda6d093a5637e783f5c4fc03c2c722"]
---

# 前身 · [control] Bind complete intents once per native operation in protocol 5 等 6 项

2026-10-10 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`tools`、`tests/fixtures`、`src/scripts`。

## [control] Bind complete intents once per native operation in protocol 5

2026-10-10T11:59+08:00 · `4a322de3c69122e669a2c14192faddbf7b77656f`

源码或验证入口 `python/tests/test_native_launch.py`、`python/tests/test_native_pointer.py`、`python/tests/test_native_queries.py`、`python/tests/test_app_observation.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4a322de3c69122e669a2c14192faddbf7b77656f)

## [control] Record protocol 5 intent ownership and verified execution evidence

2026-10-10T12:03+08:00 · `acb5420ca8106957cf8294de5507491630290675`

源码或验证入口 `docs/api/protocol.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/acb5420ca8106957cf8294de5507491630290675)

## [control] Document v5 execution boundaries and current readiness evidence

2026-10-10T13:09+08:00 · `9ee7a62290ae294991ce576ee9200d2386ec84a8`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9ee7a62290ae294991ce576ee9200d2386ec84a8)

## [control] Connect public Python objects to one v5 execution session

2026-10-10T13:47+08:00 · `9e449d30d01321fd93fa9cfc482fa018b822f92e`

源码或验证入口 `python/tests/test_target_query.py`、`tools/acceptance/v5-public-api.py`、`python/tests/test_native_client.py`、`python/src/computer_use/client/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9e449d30d01321fd93fa9cfc482fa018b822f92e)

## [control] Guard composed targets with operation-scoped selection facts

2026-10-10T22:00+08:00 · `37b75e1f2ec07389257d98261f8dcb05b1f35741`

源码或验证入口 `python/tests/test_scroll_query.py`、`python/tests/test_selection_basis.py`、`tools/acceptance/v5-native-actions.py`、`python/tests/test_control_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/37b75e1f2ec07389257d98261f8dcb05b1f35741)

## [control] Add native selected-text edits and mutation guards

2026-10-10T23:43+08:00 · `a64172c6deda6d093a5637e783f5c4fc03c2c722`

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`python/tests/test_execution_engine.py`、`tools/acceptance/v5-selection-basis.py`、`src/backends/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a64172c6deda6d093a5637e783f5c4fc03c2c722)

[同月目录](INDEX.md)

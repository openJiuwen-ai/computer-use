---
topics: ["input-routing", "window-observation", "verification", "architecture"]
sources: ["git:cua-programmatic-toolkit:98c2eea303a6056cafb6a942124ba0e770671e4e", "git:cua-programmatic-toolkit:3bde60c921ce2e13e5e7f469c3af771ff0487d04", "git:cua-programmatic-toolkit:d7ded1741e43a79ba28ae3d0b445b32d67d6691e", "git:cua-programmatic-toolkit:5f193e46bf4069f4db3ad9620c1f1c11378f7e1a", "git:cua-programmatic-toolkit:e3d499626f4b65482adc51901f30a1c80b48c14c", "git:cua-programmatic-toolkit:268fceaf94419b21e4e8fee1b11a012544ae63ad", "git:cua-programmatic-toolkit:27753ae42ff5854bb25d7ecae6a93f3fee0a4233"]
---

# 前身 · [control] Add addressed text replacement to the v5 execution chain 等 7 项

2026-10-10 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`tests/fixtures`、`tools`、`src/scripts`。

## [control] Add addressed text replacement to the v5 execution chain

2026-10-10T02:34+08:00 · `98c2eea303a6056cafb6a942124ba0e770671e4e`

Declare a bounded AXValue replacement unit for independent text controls. The Python engine chooses it without requiring unrelated keyboard focus; native scope and contract checks run again at the dispatch barrier.

源码或验证入口 `python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`src/backends/macos/Sources/Control/NativeTextUnit.swift`、`src/backends/macos/Sources/Runtime/NativeExecution.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/98c2eea303a6056cafb6a942124ba0e770671e4e)

## [control] Resolve native click and menu semantics in Python

2026-10-10T04:55+08:00 · `3bde60c921ce2e13e5e7f469c3af771ff0487d04`

源码或验证入口 `python/tests/test_execution_engine.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/execution/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3bde60c921ce2e13e5e7f469c3af771ff0487d04)

## [control] Add guarded Unicode insertion and explicit paste units

2026-10-10T06:16+08:00 · `d7ded1741e43a79ba28ae3d0b445b32d67d6691e`

源码或验证入口 `python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/client/connection.py`、`src/backends/macos/Sources/Control/Input.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d7ded1741e43a79ba28ae3d0b445b32d67d6691e)

## [control] Add captured-window pointer units to v5 execution

2026-10-10T07:19+08:00 · `5f193e46bf4069f4db3ad9620c1f1c11378f7e1a`

源码或验证入口 `python/tests/test_native_pointer.py`、`python/tests/test_execution_engine.py`、`tools/acceptance/v5-native-pointer.py`、`python/src/computer_use/execution/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5f193e46bf4069f4db3ad9620c1f1c11378f7e1a)

## [control] Negotiate pointer context fields with native drivers

2026-10-10T07:21+08:00 · `e3d499626f4b65482adc51901f30a1c80b48c14c`

源码或验证入口 `python/tests/test_native_transport.py`、`python/src/computer_use/execution/transport.py`、`tests/fixtures/v5-driver.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e3d499626f4b65482adc51901f30a1c80b48c14c)

## [control] Document v5 pointer contracts and verification boundaries

2026-10-10T07:21+08:00 · `268fceaf94419b21e4e8fee1b11a012544ae63ad`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/268fceaf94419b21e4e8fee1b11a012544ae63ad)

## [control] Add guarded full-text replacement to v5 native execution

2026-10-10T07:51+08:00 · `27753ae42ff5854bb25d7ecae6a93f3fee0a4233`

源码或验证入口 `python/tests/test_receiver_query.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/execution/engine.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/27753ae42ff5854bb25d7ecae6a93f3fee0a4233)

[同月目录](INDEX.md)

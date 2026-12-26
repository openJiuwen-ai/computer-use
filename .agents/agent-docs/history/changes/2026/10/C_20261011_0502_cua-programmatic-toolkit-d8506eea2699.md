---
topics: ["window-observation", "performance", "build-runtime", "verification", "architecture"]
sources: ["git:cua-programmatic-toolkit:d8506eea26993d87e8a3935f0edc6ff7f23d32b7", "git:cua-programmatic-toolkit:1c43272906110746aeb27df783dc22a8900dc85a", "git:cua-programmatic-toolkit:60eb9fcc65f66058255e9f23426ca4e10a8fbd2f", "git:cua-programmatic-toolkit:ca07eccd1abd140a4c5bdbc6b3c381fbea71ac4b", "git:cua-programmatic-toolkit:d2ac9c4433a73517dff43e3fdc783b73beaf9271", "git:cua-programmatic-toolkit:3f56ec106fd528da963564147b368040fd67eeb0", "git:cua-programmatic-toolkit:472ee9befe60b8a8c27fffba1b15f7aa10264968"]
---

# 前身 · [control][read] clarify v5 boundaries and reproducible execution SDD 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`docs/status`、`docs/design`、`docs/proposals`。

## [control][read] clarify v5 boundaries and reproducible execution SDD

2026-10-11T05:02+08:00 · `d8506eea26993d87e8a3935f0edc6ff7f23d32b7`

源码或验证入口 `docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d8506eea26993d87e8a3935f0edc6ff7f23d32b7)

## [read] refresh initializing and busy native content within one budget

2026-10-11T05:15+08:00 · `1c43272906110746aeb27df783dc22a8900dc85a`

源码或验证入口 `python/tests/test_app_loading.py`、`python/tests/test_app_startup.py`、`tools/acceptance/v5-read-loading.py`、`python/tests/test_native_transport.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1c43272906110746aeb27df783dc22a8900dc85a)

## [read] document loading evidence and bounded refresh acceptance

2026-10-11T05:19+08:00 · `60eb9fcc65f66058255e9f23426ca4e10a8fbd2f`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/60eb9fcc65f66058255e9f23426ca4e10a8fbd2f)

## [control] add Python hosting and build inputs for the Windows driver

2026-10-11T06:20+08:00 · `ca07eccd1abd140a4c5bdbc6b3c381fbea71ac4b`

Launch Windows through stdio without POSIX descriptor shims, preserve strict protocol negotiation, and allow EOF cleanup before forced termination. Package the C# sources in wheels and sdists and build through the system Framework compiler.
608 Python tests pass, including real subprocess coverage of the Windows launch profile. Native Windows execution remains unverified and the C# driver still implements protocol 3, not v5.

源码或验证入口 `setup.py`、`python/src/computer_use/paths.py`、`python/tests/test_windows_host.py`、`tools/acceptance/windows-python-host.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ca07eccd1abd140a4c5bdbc6b3c381fbea71ac4b)

## [control] document Windows Python host integration and verification limits

2026-10-11T06:23+08:00 · `d2ac9c4433a73517dff43e3fdc783b73beaf9271`

源码或验证入口 `README.md`、`docs/api/agent.md`、`docs/api/protocol.md`、`docs/status/support.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d2ac9c4433a73517dff43e3fdc783b73beaf9271)

## [read] add native Linux v5 observation pipeline

2026-10-11T07:14+08:00 · `3f56ec106fd528da963564147b368040fd67eeb0`

源码或验证入口 `python/tests/test_linux_native.py`、`tools/acceptance/v5-linux-read.py`、`src/backends/linux/tests/test_runtime.py`、`python/src/computer_use/native_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3f56ec106fd528da963564147b368040fd67eeb0)

## [read] document Linux v5 observations and native verification

2026-10-11T07:20+08:00 · `472ee9befe60b8a8c27fffba1b15f7aa10264968`

源码或验证入口 `docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/472ee9befe60b8a8c27fffba1b15f7aa10264968)

[同月目录](INDEX.md)

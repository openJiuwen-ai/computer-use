---
topics: ["window-observation", "architecture"]
sources: ["git:cua-programmatic-toolkit:44f82ccd42ccfa04b0916a9c7841e7cb44e1166f", "git:cua-programmatic-toolkit:99a6eef2406cf3246d78ef669d77a3735f5e9f64", "git:cua-programmatic-toolkit:a437a3155b822a3333a81925601d66b80c8dc744", "git:cua-programmatic-toolkit:60d8acb793a1477295280487422a44fa8c2d1fe5", "git:cua-programmatic-toolkit:fa2143dad13b8e5b2caa9254ac9cb9359bb8738b", "git:cua-programmatic-toolkit:904ca337530fee4333261b6fa923e199693ff566", "git:cua-programmatic-toolkit:ca706c3bcf3cf3376afd5fc89910236e6f27063c"]
---

# 前身 · [read] compose multi-window overviews in the Python read pipeline 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`tools`、`docs/design`、`docs/proposals`、`docs/status`。

## [read] compose multi-window overviews in the Python read pipeline

2026-10-11T03:52+08:00 · `44f82ccd42ccfa04b0916a9c7841e7cb44e1166f`

源码或验证入口 `python/tests/test_native_client.py`、`python/tests/test_app_observation.py`、`python/tests/test_window_overview.py`、`tools/acceptance/v5-window-overview.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/44f82ccd42ccfa04b0916a9c7841e7cb44e1166f)

## [read] preserve acquired facts when tree presentation fails

2026-10-11T03:57+08:00 · `99a6eef2406cf3246d78ef669d77a3735f5e9f64`

源码或验证入口 `tools/acceptance/v5-public-api.py`、`python/tests/test_native_client.py`、`python/tests/test_projection_recovery.py`、`python/src/computer_use/observation/native_facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/99a6eef2406cf3246d78ef669d77a3735f5e9f64)

## [control][read] reconcile v5 architecture and current execution SDD

2026-10-11T04:04+08:00 · `a437a3155b822a3333a81925601d66b80c8dc744`

源码或验证入口 `docs/api/agent.md`、`tools/acceptance/README.md`、`skills/computer-use/README.md`、`docs/status/v5-implementation.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a437a3155b822a3333a81925601d66b80c8dc744)

## [read] account for native fields and group identical metadata

2026-10-11T04:27+08:00 · `60d8acb793a1477295280487422a44fa8c2d1fe5`

源码或验证入口 `tools/acceptance/v5-public-api.py`、`python/tests/test_fact_accounting.py`、`tools/acceptance/v5-read-presentation.py`、`python/src/computer_use/observation/render.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/60d8acb793a1477295280487422a44fa8c2d1fe5)

## [read] document field accounting and cross-app evidence

2026-10-11T04:29+08:00 · `fa2143dad13b8e5b2caa9254ac9cb9359bb8738b`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fa2143dad13b8e5b2caa9254ac9cb9359bb8738b)

## [read] account for relations after hierarchy projection

2026-10-11T04:44+08:00 · `904ca337530fee4333261b6fa923e199693ff566`

源码或验证入口 `python/tests/test_table_facts.py`、`python/tests/test_native_facts.py`、`python/tests/test_projection_recovery.py`、`python/tests/test_relation_accounting.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/904ca337530fee4333261b6fa923e199693ff566)

## [read] document projected relationship coverage and acceptance

2026-10-11T04:48+08:00 · `ca706c3bcf3cf3376afd5fc89910236e6f27063c`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ca706c3bcf3cf3376afd5fc89910236e6f27063c)

[同月目录](INDEX.md)

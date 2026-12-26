---
topics: ["architecture"]
sources: ["git:cua-programmatic-toolkit:4f417f51cf2a5fd3cb8eafabfbee9cfb62ab0231", "git:cua-programmatic-toolkit:85389a9dec9e7c739235fee20d267e6eda587e96", "git:cua-programmatic-toolkit:eee79056071f2f094fb0e8312b8894cd9dc54294", "git:cua-programmatic-toolkit:40a19c46b099f15ab4e380d8b24dc4e82e2b1d68", "git:cua-programmatic-toolkit:237dc902b507afbf62c3858e2d4da43c71e06710", "git:cua-programmatic-toolkit:ed911c3e4b7b535fbd04123ca29c923531fa85ee", "git:cua-programmatic-toolkit:457f52b8d488ca510eaa5353da784ff7566ed066"]
---

# [Linux] 前身 · [v6][D0] Freeze directory refactoring plan and behavior baseline 等 7 项

2026-10-20 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/computer_use`、`backends`、`src/interaction`、`src/backends`、`tests`。

## [v6][D0] Freeze directory refactoring plan and behavior baseline

2026-10-20T12:02+08:00 · `4f417f51cf2a5fd3cb8eafabfbee9cfb62ab0231`

源码或验证入口 `docs/README.md`、`docs/status/README.md`、`docs/proposals/README.md`、`docs/proposals/v6/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4f417f51cf2a5fd3cb8eafabfbee9cfb62ab0231)

## [v6][D5-linux] Organize native pipelines and narrow pass dependencies

2026-10-20T12:31+08:00 · `85389a9dec9e7c739235fee20d267e6eda587e96`

源码或验证入口 `src/computer_use/scripts/native.py`、`backends/linux/tests/test_structure.py`、`backends/linux/src/computer_use_linux/x11.py`、`backends/linux/tests/test_native_pipelines.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/85389a9dec9e7c739235fee20d267e6eda587e96)

## [v6][D2-D4] Consolidate request pipelines and single-owner session state

2026-10-20T12:52+08:00 · `eee79056071f2f094fb0e8312b8894cd9dc54294`

Move read/write/query flows below one typed SessionPipeline; isolate each Pass and borrow narrow services without changing public behavior.

源码或验证入口 `src/computer_use/_json.py`、`src/computer_use/client/host.py`、`src/computer_use/mcp/runtime.py`、`tools/acceptance/v5-deep-read.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/eee79056071f2f094fb0e8312b8894cd9dc54294)

## [v6][D6] Refresh architecture links and record refactoring acceptance

2026-10-20T12:54+08:00 · `40a19c46b099f15ab4e380d8b24dc4e82e2b1d68`

源码或验证入口 `docs/design/read.md`、`docs/api/protocol.md`、`docs/design/README.md`、`docs/design/control.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/40a19c46b099f15ab4e380d8b24dc4e82e2b1d68)

## [refactor] Merge v6 pipeline worktree into main

2026-10-20T14:36+08:00 · `237dc902b507afbf62c3858e2d4da43c71e06710`

Merge worktree 40a19c46 while retaining main through db9fcd29.
Move incoming Windows/Linux fixes, new native sources and tests into the

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/237dc902b507afbf62c3858e2d4da43c71e06710)

## [refactor] Separate SDK, native backends, integrations and tools

2026-10-20T18:44+08:00 · `ed911c3e4b7b535fbd04123ca29c923531fa85ee`

Place the Python SDK directly under src and platform drivers under src/backends. Move MCP, ReAct, trace reader, experience support, Decision experiments and maintenance tooling into their own component roots.
Update explicit package mappings, native resources, console entrypoints, tests, documentation and Skills while preserving public SDK signatures, tool names, command names and execution behavior.

源码或验证入口 `setup.py`、`src/_json.py`、`src/paths.py`、`src/types.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ed911c3e4b7b535fbd04123ca29c923531fa85ee)

## [refactor] Clarify Pipeline and Pass declarations without changing execution

2026-10-20T19:59+08:00 · `457f52b8d488ca510eaa5353da784ff7566ed066`

Add explicit build composition and typed Pass definitions, migrate read/write declarations, and extend architecture checks. Preserve business callbacks, state ownership, native drivers, and diagnostic paths.
Validation: 1,839 tests passed, 95 skipped; 18 read/write behavior cases and 4,809 diagnostic events match the previous implementation.

源码或验证入口 `scripts/check.py`、`src/pipeline/core.py`、`src/pipeline/__init__.py`、`src/interaction/pipeline.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/457f52b8d488ca510eaa5353da784ff7566ed066)

[同月目录](INDEX.md)

---
topics: ["agent-integration", "documentation", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:45170d1a89d69b5a21ddda1aec325460ba487d50", "git:cua-programmatic-toolkit:cd918b7995b4b5aab2a1a98a89cd03c730d28373", "git:cua-programmatic-toolkit:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 前身 · [docs] Draft the v6 agent Python API 等 3 项

2026-10-20 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tools`、`src/computer_use`、`tests/integration`、`docs/archive`、`tests/interaction`。

## [docs] Draft the v6 agent Python API

2026-10-20T14:16+08:00 · `45170d1a89d69b5a21ddda1aec325460ba487d50`

源码或验证入口 `docs/README.md`、`docs/api/README.md`、`docs/proposals/README.md`、`docs/proposals/v6/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/45170d1a89d69b5a21ddda1aec325460ba487d50)

## [agent] Implement v6 Python API with scoped UI objects and cursor reads

2026-10-20T16:29+08:00 · `cd918b7995b4b5aab2a1a98a89cd03c730d28373`

源码或验证入口 `src/computer_use/types.py`、`docs/api/agent.examples.py`、`src/computer_use/__init__.py`、`src/computer_use/mcp/server.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cd918b7995b4b5aab2a1a98a89cd03c730d28373)

## [agent] Complete v6 consumer migration and retire legacy runtime paths

2026-10-20T17:25+08:00 · `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`

Migrate Decision and current acceptance consumers to the v6 SDK and native protocol 5. Isolate historical protocols in test fixtures, archive retired probes, and align the current guides and execution specification.
Validation: 1,829 tests passed, 79 skipped; 48 installed-wheel tests passed; packaging, documentation, and architecture checks passed.

源码或验证入口 `src/computer_use/mcp/server.py`、`src/computer_use/protocol/png.py`、`tools/acceptance/v5-deep-read.py`、`tools/acceptance/v5-linux-key.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a5cf4d9fa478b9db645b808e3688f8dd6a94097b)

[同月目录](INDEX.md)

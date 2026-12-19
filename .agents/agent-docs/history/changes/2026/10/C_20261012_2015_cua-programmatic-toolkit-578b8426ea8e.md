---
topics: ["window-observation", "agent-integration", "documentation"]
sources: ["git:cua-programmatic-toolkit:578b8426ea8e0135ebf8767e98f4b2d20397fbc4", "git:cua-programmatic-toolkit:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 前身 · [control] [read] Consolidate the Python toolkit and retire TypeScript 等 2 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`backends`、`src/backends`、`src/computer_use`、`tools`。

## [control] [read] Consolidate the Python toolkit and retire TypeScript

2026-10-12T20:15+08:00 · `578b8426ea8e0135ebf8767e98f4b2d20397fbc4`

Move the SDK to src/computer_use, native drivers to backends, and shared
assets and examples into their own top-level directories. Remove the

源码或验证入口 `setup.py`、`src/index.ts`、`src/errors.ts`、`src/mcp/index.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/578b8426ea8e0135ebf8767e98f4b2d20397fbc4)

## [read] Update documentation for the Python-only repository

2026-10-12T20:15+08:00 · `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`

Describe the consolidated Python source layout, uv deployment, native
build and test commands, and the remaining browser-only npm tooling.

源码或验证入口 `docs/api/agent.d.ts`、`docs/api/protocol.d.ts`、`docs/api/agent.examples.ts`、`docs/api/protocol.examples.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6d493fa0b2244d0b0a2b476b76baf063ff4eec74)

[同月目录](INDEX.md)

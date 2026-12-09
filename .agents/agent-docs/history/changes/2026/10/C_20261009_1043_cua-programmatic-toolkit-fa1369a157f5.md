---
topics: ["agent-integration", "preview", "architecture", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:fa1369a157f5389ac2d83e010c5d784f6b165c41", "git:cua-programmatic-toolkit:8f8b50e07bb05c9fb302ff66741340b4a8f5aa66", "git:cua-programmatic-toolkit:afea7117698ede5c557b37ff235ee4aec68fe56a", "git:cua-programmatic-toolkit:f69cad2405d62d8140a5577b3cedcbaf666b437a", "git:cua-programmatic-toolkit:ed80c7c8cc59d142c794983c755ea1aa550fc5e7", "git:cua-programmatic-toolkit:b07ea00374547d4245558546eef89fdbff58fb8f", "git:cua-programmatic-toolkit:5ef2e29d0e0c625f6e61d0636295c27b406e8245"]
---

# 前身 · [agent] Improve Compile reuse, platform support and desktop feedback 等 7 项

2026-10-09 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/archive`、`python`、`tools`、`src/backends`、`tests/integration`。

## [agent] Improve Compile reuse, platform support and desktop feedback

2026-10-09T10:43+08:00 · `fa1369a157f5389ac2d83e010c5d784f6b165c41`

Improve evidence-based package generation, parameter binding, validation,
execution summaries and publication completion. Keep Compile unrestricted

源码或验证入口 `src/mcp/index.ts`、`src/mcp/output.ts`、`src/mcp/runtime.ts`、`src/mcp/session.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fa1369a157f5389ac2d83e010c5d784f6b165c41)

## [agent] Add glass cursor design and preview assets

2026-10-09T10:44+08:00 · `8f8b50e07bb05c9fb302ff66741340b4a8f5aa66`

源码或验证入口 `docs/assets/agent-pointer/cursor-glass.svg`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8f8b50e07bb05c9fb302ff66741340b4a8f5aa66)

## [agent] Develop directly on main by default

2026-10-09T10:48+08:00 · `afea7117698ede5c557b37ff235ee4aec68fe56a`

源码或验证入口 `AGENTS.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/afea7117698ede5c557b37ff235ee4aec68fe56a)

## [agent] Strengthen experience compilation and acceptance workflows

2026-10-09T14:56+08:00 · `f69cad2405d62d8140a5577b3cedcbaf666b437a`

源码或验证入口 `src/mcp/index.ts`、`src/mcp/runtime.ts`、`src/mcp/session.ts`、`src/library/execution.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f69cad2405d62d8140a5577b3cedcbaf666b437a)

## [agent] Migrate SDK, MCP and tools to Python for v4-py

2026-10-09T14:57+08:00 · `ed80c7c8cc59d142c794983c755ea1aa550fc5e7`

源码或验证入口 `setup.py`、`python/tests/parity/hints.py`、`python/tests/test_runtime.py`、`python/tests/test_startup.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ed80c7c8cc59d142c794983c755ea1aa550fc5e7)

## [agent] Add ReAct task state, context compaction and experience controls

2026-10-09T20:41+08:00 · `b07ea00374547d4245558546eef89fdbff58fb8f`

Provide host-side Bash and todo tools, preserve user instructions during context compaction, and coordinate observation history after shell effects.

源码或验证入口 `src/mcp/index.ts`、`src/mcp/runtime.ts`、`src/mcp/session.ts`、`tests/integration/mcp.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b07ea00374547d4245558546eef89fdbff58fb8f)

## [agent] Sync main updates with the Python v4-py runtime

2026-10-09T21:11+08:00 · `5ef2e29d0e0c625f6e61d0636295c27b406e8245`

Merge GitCode main through b07ea00, including native interaction surfaces, field editors, demo foreground routing, and pointer compositing.
Validation: Python 122 tests and 3,648 subtests; TypeScript 652 tests; ReAct 240 tests; macOS native and Linux suites; documentation, Skill, protocol, asset, and example type checks. Record scope and limits in the main-sync acceptance report.

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5ef2e29d0e0c625f6e61d0636295c27b406e8245)

[同月目录](INDEX.md)

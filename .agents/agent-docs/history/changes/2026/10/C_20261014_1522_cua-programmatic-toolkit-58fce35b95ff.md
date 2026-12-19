---
topics: ["window-observation", "build-runtime", "agent-integration", "architecture", "documentation"]
sources: ["git:cua-programmatic-toolkit:58fce35b95ffc01d625af43d387a9e5e624a1282", "git:cua-programmatic-toolkit:6b0e42032bf591c3ca8a4058bdc2025799c465ab", "git:cua-programmatic-toolkit:033ceb3744a0f9596bc1b47bff21ffcf8eba3b06", "git:cua-programmatic-toolkit:96d7e81962129707ddbcdc2fdd53859ea2ff1cd8", "git:cua-programmatic-toolkit:47982dd250621e2acd4d5a1b1e0b24ab16c54746", "git:cua-programmatic-toolkit:6a535b00db53b7b31d199416726b546e8c5cdeaf"]
---

# [Windows] 前身 · [read] Preserve native facts and compact full accessibility observations 等 6 项

2026-10-14 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`src/computer_use`、`tests`、`tools`、`docs/research`。

## [read] Preserve native facts and compact full accessibility observations

2026-10-14T15:22+08:00 · `58fce35b95ffc01d625af43d387a9e5e624a1282`

Separate compact presentation from captured native details, compose actionable controls, preserve text and relations, and number each observation without rebinding existing elements.

源码或验证入口 `src/computer_use/types.py`、`tools/acceptance/v5-deep-read.py`、`src/computer_use/client/native.py`、`src/computer_use/protocol/facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/58fce35b95ffc01d625af43d387a9e5e624a1282)

## [control] Harden menu attachment and native operation lifecycle

2026-10-14T15:22+08:00 · `6b0e42032bf591c3ca8a4058bdc2025799c465ab`

Distinguish local popup actions from application menus, validate attached menu paths and composite pointer members, and bound native AX messaging.

源码或验证入口 `tools/acceptance/v5-local-menu.py`、`src/computer_use/execution/menu.py`、`src/computer_use/execution/query.py`、`src/computer_use/execution/engine.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6b0e42032bf591c3ca8a4058bdc2025799c465ab)

## [read] [control] Implement Windows UIA discovery, isolated reads and desktop input

2026-10-14T15:22+08:00 · `033ceb3744a0f9596bc1b47bff21ffcf8eba3b06`

Add window-scoped discovery, cached UIA properties and text, provider timeout isolation and recovery, and Windows Graphics Capture fallback.

源码或验证入口 `backends/windows/Driver.cs`、`backends/windows/Native.cs`、`backends/windows/Program.cs`、`backends/windows/NativeRead.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/033ceb3744a0f9596bc1b47bff21ffcf8eba3b06)

## [agent] Enable Windows local startup and managed remote desktop sessions

2026-10-14T15:22+08:00 · `96d7e81962129707ddbcdc2fdd53859ea2ff1cd8`

Run the local ReAct agent with automatic MCP configuration and an exclusive desktop default on Windows. Add interactive-session bridging, Job-managed Python workers, remote source synchronization, and parent-process cleanup.
Validation: 1,568 Python tests passed (22 skipped), documentation/Skill checks passed, macOS native build and focused Swift checks passed.

源码或验证入口 `src/computer_use/mcp/server.py`、`tools/windows_remote/remote.py`、`src/computer_use/mcp/runtime.py`、`src/computer_use/mcp/session.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/96d7e81962129707ddbcdc2fdd53859ea2ff1cd8)

## [read] [control] Align v5 skills, architecture and platform support documentation

2026-10-14T15:23+08:00 · `47982dd250621e2acd4d5a1b1e0b24ab16c54746`

Describe captured details, per-observation element numbers, current Windows capabilities and remaining limits. Refresh generated platform Skills and record the Windows local Agent startup and final regression checks while keeping dated acceptance his…

源码或验证入口 `src/computer_use/scripts/skills.py`、`AGENTS.md`、`README.md`、`docs/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/47982dd250621e2acd4d5a1b1e0b24ab16c54746)

## [docs] Add Windows development handoff

2026-10-14T17:18+08:00 · `6a535b00db53b7b31d199416726b546e8c5cdeaf`

源码或验证入口 `docs/README.md`、`docs/guides/README.md`、`docs/guides/windows-development-handoff.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6a535b00db53b7b31d199416726b546e8c5cdeaf)

[同月目录](INDEX.md)

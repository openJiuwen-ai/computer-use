---
topics: ["agent-integration", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:adf5364df62ec2d4ed4a867c2c605334ca348296", "git:cua-programmatic-toolkit:1cf9692df70d54199b4f9f153073348817a10d8c", "git:cua-programmatic-toolkit:9d2c1e163f4a0f4e271b28ba8bc23fc39fd2f546", "git:cua-programmatic-toolkit:b5103106e7553cf7b56f2cbd03879ac7bddd38a5", "git:cua-programmatic-toolkit:f89aa3b6e149f6f41e02129fc7621ed24be7d940", "git:cua-programmatic-toolkit:8a323bbea5c8d9fbca05fe11b703f3f6858b96ae", "git:cua-programmatic-toolkit:3794afeb6135830a2540c6adf996e90c905aa8d7"]
---

# 前身 · [agent] Release v0.2 computer-use toolkit and local ReAct quickstart 等 7 项

2026-09-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tools`、`docs`、`src/backends`、`src/tests`、`README.md`。

## [agent] Release v0.2 computer-use toolkit and local ReAct quickstart

2026-09-15T17:08+08:00 · `adf5364df62ec2d4ed4a867c2c605334ca348296`

Add native focus, compact accessibility observations, image provenance, and execution diagnostics. Improve window targeting and model stream handling, include acceptance fixtures, and document local and SSH deployment.

源码或验证入口 `src/mcp/index.ts`、`src/mcp/journal.ts`、`src/mcp/runtime.ts`、`src/mcp/session.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/adf5364df62ec2d4ed4a867c2c605334ca348296)

## [agent] Clarify the Agent-facing MCP tool interface

2026-09-15T17:11+08:00 · `1cf9692df70d54199b4f9f153073348817a10d8c`

源码或验证入口 `README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1cf9692df70d54199b4f9f153073348817a10d8c)

## [agent] Document automatic local MCP configuration

2026-09-15T17:13+08:00 · `9d2c1e163f4a0f4e271b28ba8bc23fc39fd2f546`

源码或验证入口 `README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9d2c1e163f4a0f4e271b28ba8bc23fc39fd2f546)

## [agent] Remove ReAct execution step limits

2026-09-15T17:29+08:00 · `b5103106e7553cf7b56f2cbd03879ac7bddd38a5`

Run each turn until the model responds or execution is interrupted. Remove maxSteps from configuration, prompts and terminal handling, and verify long turns and legacy configurations.

源码或验证入口 `README.md`、`tools/react_demo/README.md`、`tools/react_demo/agent.mjs`、`tools/react_demo/terminal.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b5103106e7553cf7b56f2cbd03879ac7bddd38a5)

## [agent] Simplify CLI setup and remove Finder launcher

2026-09-15T17:36+08:00 · `f89aa3b6e149f6f41e02129fc7621ed24be7d940`

Use npm run setup for dependency installation, backend builds and initial configuration, and npm start for normal runs. Keep automatic local MCP paths and explicit remote targets, and remove the double-click launcher and editor-opening flow.

源码或验证入口 `README.md`、`package.json`、`tools/react_demo/README.md`、`tools/react_demo/index.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f89aa3b6e149f6f41e02129fc7621ed24be7d940)

## [agent] Reorganize README into QuickStart and Advanced

2026-09-15T17:38+08:00 · `8a323bbea5c8d9fbca05fe11b703f3f6858b96ae`

源码或验证入口 `README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8a323bbea5c8d9fbca05fe11b703f3f6858b96ae)

## [agent] Select native files without raising LibreOffice dialogs

2026-09-15T23:13+08:00 · `3794afeb6135830a2540c6adf996e90c905aa8d7`

源码或验证入口 `src/backends/macos/Sources/BackgroundEvents.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`skills/computer-use/SKILL.md`、`docs/computer-use-api.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3794afeb6135830a2540c6adf996e90c905aa8d7)

[同月目录](INDEX.md)

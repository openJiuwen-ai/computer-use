---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:b05d22ac95afd8aae7d7f57e1843487d033103c7", "git:cua-programmatic-toolkit:f20a914910f187f6c463f873833ce4eb1f046b04", "git:cua-programmatic-toolkit:6bacd3cd0a1ed62e5453808a605469026b887e0f", "git:cua-programmatic-toolkit:00b26f4a8fc54eea4f5490dd2f0cc0cb1f85dee4"]
---

# [Windows] 前身 · [agent] Keep readable element references stable across observations 等 4 项

2026-09-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/tests`、`docs`、`src/backends`、`skills`、`src/client`。

## [agent] Keep readable element references stable across observations

2026-09-15T21:59+08:00 · `b05d22ac95afd8aae7d7f57e1843487d033103c7`

Use native AX identity to retain readable, collision-safe names while issuing fresh action tokens on every read. Update diffs, protocol examples and reference regression coverage.
Validation: 59 SDK/MCP tests, native rendering/reference checks, type checks and real AppKit reference lifecycle checks.

源码或验证入口 `src/tests/desktop.ts`、`src/protocol/types.ts`、`src/tests/mcp.test.ts`、`src/client/computer.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b05d22ac95afd8aae7d7f57e1843487d033103c7)

## [agent] Read known apps directly and clarify full observations

2026-09-15T22:29+08:00 · `f20a914910f187f6c463f873833ce4eb1f046b04`

源码或验证入口 `skills/computer-use/SKILL.md`、`docs/background-input-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f20a914910f187f6c463f873833ce4eb1f046b04)

## [agent] Return complete observations for explicit menu queries

2026-09-15T23:25+08:00 · `6bacd3cd0a1ed62e5453808a605469026b887e0f`

源码或验证入口 `src/client/computer.ts`、`src/tests/references.test.ts`、`skills/computer-use/SKILL.md`、`docs/computer-use-api.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6bacd3cd0a1ed62e5453808a605469026b887e0f)

## [agent] Validate input windows before reporting possible side effects

2026-09-15T23:57+08:00 · `00b26f4a8fc54eea4f5490dd2f0cc0cb1f85dee4`

源码或验证入口 `src/tests/desktop.ts`、`src/backends/macos/Sources/Driver.swift`、`docs/osworld-004-background.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/00b26f4a8fc54eea4f5490dd2f0cc0cb1f85dee4)

[同月目录](INDEX.md)

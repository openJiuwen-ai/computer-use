---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:34b3b603d35bdbdb8a13ba508efe54bdb691e504"]
---

# 前身 · [agent] Simplify menu reads and improve window targeting and stream handling

2026-09-17 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/tests`、`src/backends`、`docs`、`tools`、`src/client`。

## [agent] Simplify menu reads and improve window targeting and stream handling

2026-09-17T11:56+08:00 · `34b3b603d35bdbdb8a13ba508efe54bdb691e504`

Allow menu paths to end at commands, expose submenu markers, and report useful path errors without executing actions. Add read-only window selection and summaries, restore numeric element references, and allow foreground targets in shared mode.
Accept empty usage tails after model stream completion while rejecting late content. Update the Skill, API documentation, and native acceptance fixtures.

源码或验证入口 `src/tests/desktop.ts`、`src/protocol/types.ts`、`src/tests/mcp.test.ts`、`src/client/computer.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/34b3b603d35bdbdb8a13ba508efe54bdb691e504)

[同月目录](INDEX.md)

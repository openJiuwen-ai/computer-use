---
topics: ["window-observation", "architecture"]
sources: ["git:cua-programmatic-toolkit:6429ed97f0eb79af0ebae869648b44d68f286896", "git:cua-programmatic-toolkit:5697d0b27424371373f5314eb13004e01a7ada2a", "git:cua-programmatic-toolkit:b39e13ea4f800a0e55308cb63e3076b66cfedf2e"]
---

# 前身 · [read] Compact accessibility trees while preserving semantic boundaries 等 3 项

2026-09-30 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/client`、`docs/architecture`、`tests/integration`、`src/observation`、`docs/api`。

## [read] Compact accessibility trees while preserving semantic boundaries

2026-09-30T22:42+08:00 · `6429ed97f0eb79af0ebae869648b44d68f286896`

Inline compatible wrapper chains and short text fragments without merging their references or actions. Preserve incomplete children, semantic groups and independent controls, and expand compact layouts before diff comparison.

源码或验证入口 `src/observation/tree.ts`、`src/observation/chains.ts`、`src/observation/render.ts`、`src/observation/snapshot.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6429ed97f0eb79af0ebae869648b44d68f286896)

## [read] Require explicit observations after actions

2026-09-30T22:44+08:00 · `5697d0b27424371373f5314eb13004e01a7ada2a`

Remove automatic post-action tree and screenshot reads from the SDK, MCP runtime and human debugger. Keep action receipts automatic, preserve explicit read presentation and image ownership, and update failure, cancellation and deadline tests.

源码或验证入口 `src/mcp/index.ts`、`src/client/host.ts`、`src/mcp/runtime.ts`、`src/mcp/session.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5697d0b27424371373f5314eb13004e01a7ada2a)

## [read] Document v4 and the current explicit observation contract

2026-09-30T22:55+08:00 · `b39e13ea4f800a0e55308cb63e3076b66cfedf2e`

Label the current project documentation as v4 and distinguish release 0.0.1 from wire protocol version 3. Keep historical evidence under its original versions and replace obsolete migration and automatic-read descriptions with current behavior.

源码或验证入口 `docs/api/protocol.examples.ts`、`README.md`、`docs/README.md`、`docs/api/agent.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b39e13ea4f800a0e55308cb63e3076b66cfedf2e)

[同月目录](INDEX.md)

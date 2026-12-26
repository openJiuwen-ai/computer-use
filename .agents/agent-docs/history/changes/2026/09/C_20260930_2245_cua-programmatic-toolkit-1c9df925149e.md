---
topics: ["agent-integration", "build-runtime", "verification"]
sources: ["git:cua-programmatic-toolkit:1c9df925149e65e9ea48be4bd5e0f247c7986234", "git:cua-programmatic-toolkit:57c3b0e74ee552ef7950a586c3ab76f3356b2a2d"]
---

# 前身 · [agent] Rewrite the Computer Use skill around the current API 等 2 项

2026-09-30 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/library`、`docs/archive`、`skills`、`docs/guides`、`tests/integration`。

## [agent] Rewrite the Computer Use skill around the current API

2026-09-30T22:45+08:00 · `1c9df925149e65e9ea48be4bd5e0f247c7986234`

Keep the TypeScript API surface concise and explain explicit reads, native element queries, screenshots, input semantics and recovery. Align desktop policy and experience reuse guidance with the implemented behavior.

源码或验证入口 `skills/computer-use/SKILL.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1c9df925149e65e9ea48be4bd5e0f247c7986234)

## [agent] Improve experience package validation and diagnostics

2026-09-30T22:45+08:00 · `57c3b0e74ee552ef7950a586c3ab76f3356b2a2d`

Validate named exports and case identifiers, accept shared declared observation helpers without top-level execution, and clarify package slugs and live element queries. Record the end-to-end generation revalidation.

源码或验证入口 `src/library/learning/index.ts`、`src/library/learning/runner.ts`、`src/library/learning/static.ts`、`tests/integration/learning.test.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/57c3b0e74ee552ef7950a586c3ab76f3356b2a2d)

[同月目录](INDEX.md)

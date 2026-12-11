---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/windowless-menu-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 无窗口应用的菜单验收

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27，macOS 26.6.1、Apple Silicon。此项补齐应用启动后、第一份文档打开前的菜单操作；不增加 Agent API，也不按应用名分支。

## 验证及边界

先执行 npm run build。以下为独立、顺序执行的 UI 测试：

私有证据在 .artifacts/ga-windowless-20260927/ 及各 windowless-menu-* 目录。保留旧版失败、修复后回执／状态、完整 ReAct 轨迹、截图、桌面采样和独立产物核验；不随 Git 发布本机界面内容。现有原生菜单与惰性菜单回归另有结果，不以本测试替代整个 GA 验收。

原件涉及 原因与修改、最小原生复现、真实应用 ReAct 验收、复跑与证据。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/windowless-menu-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `a295d681ba76c89a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/windowless-menu-acceptance.zh-CN.md)

[同月目录](INDEX.md)

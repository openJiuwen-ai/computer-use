---
topics: ["action-receipts", "target-binding", "input-routing"]
sources: ["git:cua-programmatic-toolkit:bc7448445cc31751e4eae90b08f3df7802086fd5"]
---

# [macOS] 前身 · [control] Expose retained macOS click targets before dispatch

2026-10-26 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`skills`、`src/interaction`、`tests/sdk`、`docs/api`。

## [control] Expose retained macOS click targets before dispatch

2026-10-26T18:06+08:00 · `bc7448445cc31751e4eae90b08f3df7802086fd5`

Prepare offscreen elements through bounded scrolling inside the selected native
click pipeline. Resolve attached choice-list popup surfaces without changing the

源码或验证入口 `src/interaction/agent/pipeline.py`、`src/interaction/read/presentation/content.py`、`src/interaction/write/routes/selection/candidates.py`、`src/interaction/read/presentation/rendering/desktop.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bc7448445cc31751e4eae90b08f3df7802086fd5)

[同月目录](INDEX.md)

---
topics: ["input-routing", "window-observation", "preview"]
relations:
  related: ["I_20261102_src-holdout-write-01-windowless-preview-shortcut"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-78"]
---

# [macOS] 批次复盘 · HOLDOUT-WRITE-01: Windowless Preview App keyboard route unavailable

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · observed; untriaged. D03-051, 2026-10-28, frozen macos-numbers-app-handoff-candidate-20261028, exclusive, driver SHA-256 713c42a2353e5d07de617761aff89f41fa929939a4722f4f915da6bfbd250470.

状态依据 · 关闭唯一Preview文档后，新的windowless App读到菜单但App.pressKey被拒，未派发；exclusive全局Cmd+O打开面板。最终PDF标注保留仅证明补救后任务效果。

余项 · 判明windowless App键盘范围合同/实现，独立验证正确App路线；shared可行性未测。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-78`。

[相关 · HOLDOUT-WRITE-01: Windowless Preview App keyboard rout…](../11/I_20261102_src-holdout-write-01-windowless-preview-shortcut.md) · [同月目录](INDEX.md)

---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-holdout-state-01-vscode-two-window-save-conflict"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-77"]
---

# [macOS] 批次复盘 · HOLDOUT-STATE-01: VS Code two-window save produced no observed conflict

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · observed, cause untriaged; D13-008, 2026-10-28. In VS Code 1.143.1, two windows showed the same owned settings.json: A clean value 2 and B dirty value 3. A changed to 4 and saved; A's dirty marker cleared while B still displayed 3 and dirty. B's Cmd+S then removed its dirty marker without a visible conflict, and A subsequently showed 3. No comparison UI appeared. The executor restored and saved 4 in B; both windows then displayed 4 and clean.

状态依据 · 项目与独立Codex在同owned文件A clean4/B dirty3、AutoSave off、askUser条件下，B一次保存均变clean3且A同步3，没有冲突/比较；独立磁盘确认3。不能因后来恢复4判任务通过。

余项 · 复核原任务/环境对保存冲突的假设；后台首次键盘拒绝与观察超限另卡，不由本对照关闭。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-77`。

[相关 · HOLDOUT-STATE-01: VS Code two-window save produced no …](../11/I_20261104_src-holdout-state-01-vscode-two-window-save-conflict.md) · [同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT-STATE-01-vscode-two-window-save-conflict.md"]
---

# HOLDOUT-STATE-01: VS Code two-window save produced no observed conflict

原始问题快照 `HOLDOUT-STATE-01-vscode-two-window-save-conflict`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用与任务合同；归因证据：已确认。

相同已聚焦保存独立Codex也无冲突、磁盘确为3；原期望冲突/比较界面缺应用语义支持，未见项目独有保存差异。最初后台拒绝及输出过大已独立分卡。


## 定位或复核

Status: observed, cause untriaged; D13-008, 2026-10-28. In VS Code 1.143.1, two windows showed the same owned settings.json: A clean value 2 and B dirty value 3. A changed to 4 and saved; A's dirty marker cleared while B still displayed 3 and dirty.

Project tool complication: first b.pressKey('super+s') was rejected before dispatch because input context was not uniquely confirmed. A coordinate click in B's editor established the receiver, after which save was dispatched.


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT-STATE-01-vscode-two-window-save-conflict.md`。

[同月目录](INDEX.md)

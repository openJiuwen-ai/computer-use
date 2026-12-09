---
topics: ["input-routing", "window-observation", "preview"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT-WRITE-01-windowless-preview-shortcut.md"]
---

# HOLDOUT-WRITE-01: Windowless Preview App keyboard route unavailable

原始问题快照 `HOLDOUT-WRITE-01-windowless-preview-shortcut`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

Status: verified in current candidate f782a7ca (Root4bb base), signed be170dfe: original fresh foreground windowless Preview App CmdO first effect. Scope is the typed application-command cohort described below; prior zero-input evidence remains preserved.

After saving and closing the only Preview document, a newly constructed computer.app('Preview') initially hit FixedWindowInvalidated. After a fresh listApps() reported a windowless Preview instance (452), app3=computer.app(452); await app3.read() presented the application menu only; await app3.pressKey('super…


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT-WRITE-01-windowless-preview-shortcut.md`。

[同月目录](INDEX.md)

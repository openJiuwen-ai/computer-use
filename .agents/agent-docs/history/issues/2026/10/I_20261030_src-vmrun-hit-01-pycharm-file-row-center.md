---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-HIT-01-pycharm-file-row-center.md"]
---

# VMRUN-HIT-01 PyCharm observed file-row doubleclick has no confirmed center

原始问题快照 `VMRUN-HIT-01-pycharm-file-row-center`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：已评估遗留（类别2，已测版本与原场景限定，未修复）。原失败与任务结论保留。

D13-015/development-48，185d/e57ba5eb，GPT-6.1 Terra，worker01/exclusive。agent/client/mcp-bc3373ac61ae-017.json：对已观察loop.py行原element802调用click(ClickOption(count=2))，返回“element center not confirmed as this native hit target”，effect none；018 fresh树图后019用原App图坐标(137,147)双击成功打开，后续条件断点任务通过。


## 定位或复核

两份完整宿主journal已按manager提供的原bytes/SHA核验。D13-015为172114104B / 33f9d8895ae2600c0b4d2293023af9dba316c8efb6fdc7ab269bdbcc5838cfef；D13-016为488352804B / f5d6228282db380a8d8cbd60e893c91216b81e49e3315d877001a8d0f5782ff6。

dev48/017 app.element(802).click(ClickOption(count=2)) · AXRow，native 1j47hfg4jpxhi:t816，global [111,186,70,24] · journal56686 inputContext：identity/within/enabled=yes，无modal，原foreground surface；pointerHit为不同t880。56730选择拒绝；本call没有execute或prepare。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-HIT-01-pycharm-file-row-center.md`。

[同月目录](INDEX.md)

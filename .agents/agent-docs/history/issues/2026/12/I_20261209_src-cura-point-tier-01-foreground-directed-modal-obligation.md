---
topics: ["foreground", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-POINT-TIER-01-foreground-directed-modal-obligation.md"]
---

# CURA-POINT-TIER-01 — 原截图点已前台但历史模态义务强制使用全局鼠标

原始问题快照 `CURA-POINT-TIER-01-foreground-directed-modal-obligation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复、实机验证并集成 292cd75e。作者提交 30394ccdd2417c55b53c95a0dfdf61f81196a8d5。

Root501/01613原功能基线：新owned模型/正常Open→Cancel→真实Preview→Custom，唯一原App.click(1202,182)成功收起PrintSettings，但使用HID5/1/2并移动全局光标。core10 surfaces626仍保留历史modal未能复核，inputContext635 directed不可用，selector只余HID ready；639后态不倒填626。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-POINT-TIER-01-foreground-directed-modal-obligation.md`。

[同月目录](INDEX.md)

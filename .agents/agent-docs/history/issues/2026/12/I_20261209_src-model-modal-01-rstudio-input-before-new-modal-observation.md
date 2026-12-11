---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-MODAL-01-rstudio-input-before-new-modal-observation.md"]
---

# MODEL-MODAL-01：新模态出现后仍向旧范围输入

原始问题快照 `MODEL-MODAL-01-rstudio-input-before-new-modal-observation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已记录的模型观察／调用时序问题；阻挡本身未证错误，未归为项目缺陷。

D16-009 的004打开GoTo后，在同cell直接向旧App范围typeText，被已出现的模态阻断，effect none，后续Return未执行。应观察确认新状态并准确选择输入范围；不能把这个旧范围拒绝和006正确字段输入partial混成同一根因。006原正确调用及其后全选/粘贴问题保留在原WRITE01/WRITE06记录。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-MODAL-01-rstudio-input-before-new-modal-observation.md`。

[同月目录](INDEX.md)

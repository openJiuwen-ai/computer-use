---
topics: ["window-observation"]
relations:
  related: ["I_20261209_src-vmrun-app-03-freecad-qt-accessibility-dealloc-crash"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-421"]
---

# VMRUN-APP-03：FreeCAD 建体与 OBJ 导入时 Qt AX 对象释放崩溃

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 允许遗留

结论 · 明确评估第2类，限FreeCAD1.1.4/Qt6.8.3已测对象寿命崩溃；多轮取证后无安全通用SDK补丁，Computer-only Cube绕过有首效及存活证据，不外推完整OBJ或所有FreeCAD流程。

依据 · 第2类：已充分调查且有已评估绕过

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-421`。

[相关 · VMRUN-APP-03：FreeCAD 建体与 OBJ 导入时 Qt AX 对象释放崩溃](../12/I_20261209_src-vmrun-app-03-freecad-qt-accessibility-dealloc-crash.md) · [同月目录](INDEX.md)

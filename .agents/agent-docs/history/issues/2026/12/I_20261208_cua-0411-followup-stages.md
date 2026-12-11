---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0058_cua-0411-d15-009-tree-row-click-no-selection"]
sources: ["cua_issues:issues/CUA-0411/issue.md#L42"]
---

# [macOS] FreeCAD 点击网格树元素后未选择实际导出对象 · 调查与处置补记

原卡 `CUA-0411` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为元素点击等价性。 P3。

FreeCAD 对同一个网格行的 Element.click 取了 AXPress。原行未真正被选择，导出保持不可用。紧接着从同一树行改用窗内定向坐标，导出立即可用且最终导出验证通过。

原轨迹第 16 与 18 步能对齐同一网格对象及原窗口，回执明确分别为 macos.axAction.AXPress 与 macos.windowDirected.v1。

原件 `cua_issues:issues/CUA-0411/issue.md#L42`。

[原记录 · \[macOS\] FreeCAD 点击网格树元素后未选择实际导出对象](I_20261208_0058_cua-0411-d15-009-tree-row-click-no-selection.md) · [同月目录](INDEX.md)

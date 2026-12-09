---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-calib-artifact-01-keynote-pdf-parser-warning"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-42", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-42", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-42"]
---

# Keynote 导出 PDF 的解析提示

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 产物解析提示与渲染并存，尚未确定项目/解析器兼容性责任。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 产物解析提示与渲染并存，尚未确定项目/解析器兼容性责任。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用与产物工具

证据范围 · 已确认

结论 · 原Keynote导出PDF的xref把6/18/19标为in-use却给offset0，直接指向PDF文件头；pypdf提示准确对应三项。其他非零in-use均指向本对象，既有Poppler两页及内容检查通过，SDK未写PDF字节。

剩余 · 没有证明三对象是否被内容引用，也未精确定位Keynote或系统PDF导出组件版本；不能把可渲染等同完全合规。

待验 · 按导出器与解析器互操作问题评估处理/遗留；以原文件结构和内容验收为据，不新增SDK输入重试。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-42`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-42`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-42`。

[相关 · CALIB-ARTIFACT-01：Keynote 导出 PDF 的解析提示](I_20261104_src-calib-artifact-01-keynote-pdf-parser-warning.md) · [同月目录](INDEX.md)

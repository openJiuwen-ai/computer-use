---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-slicer08-write-03-coordinate-layout-shift"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-350", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-350", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-350"]
---

# SLICER08-WRITE-03 — 观察图到坐标点击之间的布局变化线索

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 截图到坐标点击之间的布局变化仍是线索，未证明项目错投；不继承Manual popup修复关闭。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 截图到坐标点击之间的布局变化仍是线索，未证明项目错投；不继承Manual popup修复关闭。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

待验 · 确认原点映射与实际准备后，仍需区分布局变化、观察时点和实际命中；两条是同一线索的主卡及重复入口，只安排一次机制调查。

## 后续归因

状态 · 待归因

责任归属 · 未定

证据范围 · 部分确定

结论 · 原图局部点按冻结映射正确变换为612,307，窗口/frame不变，无准备/滚轮/拖动；后态scroll及布局确变，业务值未见改变。

剩余 · 旧/新内容采样跨过点击，内部capture105像素未保存，无法判布局在输入前还是hover/click期间改变。

待验 · 归因缺口限定为内容布局变化时点/触发者，坐标转换和额外准备点击已排除；无证不判错投或模型选错坐标。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-350`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-350`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-350`。

[相关 · SLICER08-WRITE-03 — 观察图到坐标点击之间的布局变化线索](I_20261104_src-slicer08-write-03-coordinate-layout-shift.md) · [同月目录](INDEX.md)

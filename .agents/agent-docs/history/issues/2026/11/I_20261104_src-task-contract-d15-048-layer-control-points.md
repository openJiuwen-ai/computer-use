---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D15-048-layer-control-points.md"]
---

# TASK-CONTRACT-D15-048 — 范围层高目标与字面控制点验收的边界

原始问题快照 `TASK-CONTRACT-D15-048-layer-control-points`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：任务材料与验收；归因证据：已确认。

公开范围层高意图与criterion字面控制点方法不一致，实际3MF是range modifiers而非图形控制点；first_layer_height及legend又不足证明全部底层0.30，不能互换验收。


## 定位或复核

状态：合同/结果待root审阅，不改canonical与原attempt，非已确认SDK问题。

原公开instruction要求用可变层高将底部5mm设0.30、顶部5mm设0.10、中间0.20，再切片预览；原criterion0却字面要求z5/z35两个控制点。development-67实际采用Height range modifiers，saved3MF确认0–5=0.3、35–40=0.1、global0.2，没有图形控制点。原042实际Preview显示底/中/顶三色、217层，UIrange表一致。是否必须使用图形编辑工具是原公开规格与方法验收的潜在差异，不能事后强责模型或把equivalent范围配置直接冒称控制点。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D15-048-layer-control-points.md`。

[同月目录](INDEX.md)

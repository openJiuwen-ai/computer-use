---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-vmrun-app-02-openscad-audio-crash"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-420", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-420", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-420"]
---

# VMRUN-APP-02 OpenSCAD crash has audio main-thread stack

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · OpenSCAD崩溃虽有音频主线程栈，应用/环境与SDK机制尚未定因；后续业务成功不关闭该崩溃记录。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · OpenSCAD崩溃虽有音频主线程栈，应用/环境与SDK机制尚未定因；后续业务成功不关闭该崩溃记录。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用或系统

证据范围 · 已确认

结论 · 原IPS faulting main thread是caulk/AudioConverter/AudioUnitInitialize→QtMultimedia音频初始化SIGILL，已定位应用依赖音频调用故障域；无AX动作栈，不支持fn48复杂度确定说法。

剩余 · 音频为何初始化、翻译环境/Qt/系统哪个条件触发及同PIDMic关联未证，不等于SDK绝无触发关系。

待验 · 按应用/运行环境崩溃查上游与音频条件；Mic提示独立归433，不以fn16成功声称已修。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-420`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-420`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-420`。

[相关 · VMRUN-APP-02 OpenSCAD crash has audio main-thread stac…](I_20261104_src-vmrun-app-02-openscad-audio-crash.md) · [同月目录](INDEX.md)

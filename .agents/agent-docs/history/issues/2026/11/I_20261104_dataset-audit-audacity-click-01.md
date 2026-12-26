---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-audacity-click-01-audacity-open-add-track"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-16", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-16", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-16"]
---

# AUDACITY-CLICK-01：Audacity Open按钮点击后出现Add track

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · Open后AddTrack偏差缺当时即时图/成功hit，未证明SDK错投。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · Open后AddTrack偏差缺当时即时图/成功hit，未证明SDK错投。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

待验 · 缺少当时即时界面/成功命中证据，优先核对命令、目标与实际窗口，确认是否存在非预期操作，不能凭界面名称判定错投。

## 后续归因

状态 · 待归因

责任归属 · 未定

证据范围 · 部分确定

结论 · 模型依据最新Open原引用，SDK在原框中心向稳定原前台/窗口发送唯一HID序列；同位置新AX控件却变为Add track。

剩余 · 缺008—011对应PNG及成功时精确控件hit，无法区分应用AX标签/对象变化、布局状态与具体输入命中。

待验 · 保留高风险线索，优先补同次界面/原对象动作证据；目前不定错目标P1，也不认模型误点。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-16`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-16`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-16`。

[相关 · AUDACITY-CLICK-01：Audacity Open按钮点击后出现Add track](I_20261104_src-audacity-click-01-audacity-open-add-track.md) · [同月目录](INDEX.md)

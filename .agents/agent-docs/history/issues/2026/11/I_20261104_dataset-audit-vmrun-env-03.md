---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-vmrun-env-03-empty-experience-library"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-429", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-429", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-429"]
---

# VMRUN-ENV-03：空经验库缺少README导致任务观察批次提前失败

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 经验库README缺失现象及阻断语句顺序明确，但空库是否允许无入口、技能/环境交付责任未定；后续exists绕过不补齐原缺失合同。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 经验库README缺失现象及阻断语句顺序明确，但空库是否允许无入口、技能/环境交付责任未定；后续exists绕过不补齐原缺失合同。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 已解决

责任归属 · 模型与技能示例

证据范围 · 已确认

结论 · 精确767c原合同允许缺失/空经验库，无README不是环境违反交付；无保护read_text先于app.read引异常，后句未运行。D16-007/其它先read后异常者已观察有效，不能整cell判零效果。

剩余 · 技能无保护示例增加诱导，归因不能简单说模型无视合同；非空缺索引须另核，不外推。

待验 · 436已记录派发exists守卫并正常继续业务，确认流程纠正；关闭为问题澄清，保留全部原FileNotFound及语句进度，不补造业务成功。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-429`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-429`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-429`。

[相关 · VMRUN-ENV-03：空经验库缺少README导致任务观察批次提前失败](I_20261104_src-vmrun-env-03-empty-experience-library.md) · [同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/READ-DETAILS-01-default-decision-facts.md"]
---

# READ-DETAILS-01：默认观察隐藏了部分操作决策事实

原始问题快照 `READ-DETAILS-01-default-decision-facts`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

最小用例分别证明以下事实在已采到时仅存在于详情，改变后默认正文和 diff 均保持不变：

numeric_value.minimum/maximum/small_step/large_step：音量 Value: 50 的 maximum=100、step=1 与 maximum=200、step=5 无法从正文区分。


## 定位或复核

A/B/C：已修复并验证观察合同。 565首版未直接合入；四项审核退化修订为32de后，root串行cherry-pick至904be448/51f981b6。独立复审原三例、360形状、数值正负边界和真实注册绑定链通过；root在实际组合分支再次运行26机制方法/62子断言、原三例与429文件架构检查，全部通过。

候选四项退化：已修复并验证。 消隐菜单保留同scope目的地；默认diff仅消费实际公开动作及其公开次序；关系的后代限制进入完整性和说明；受限数值报告不能作为确定适用性依据。代码与最小还原/绑定回归同批提交。原565红例和审核证据不覆盖。


来源 `cua_issues:historical/source-records/cua-dataset/READ-DETAILS-01-default-decision-facts.md`。

[同月目录](INDEX.md)

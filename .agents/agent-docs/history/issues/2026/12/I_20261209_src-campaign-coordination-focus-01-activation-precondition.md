---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-FOCUS-01-activation-precondition.md"]
---

# CAMPAIGN-COORDINATION-FOCUS-01：将 focus 准备误当作必须置前

原始问题快照 `CAMPAIGN-COORDINATION-FOCUS-01-activation-precondition`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：协调约束已纠正，匹配前台状态的补充取证待完成。归属：协调者对接口语义和测试准备的解释问题，非 SDK focus 故障。

关联 DIVERSE-WRITE-06。为补原前台状态下的能力查询，协调者把准备限定为一次 Element.focus()，并要求仍未置前就停止。会话 47c6173ca432 在自有 Keynote PID37351 / Window146 上得到已验证的键盘接收者，随后独立观察仍为后台。focus 的合同是使目标可接收输入，允许后台成功；因此该事实没有证明正常 GUI 无法将应用置前。过窄的测试准备约束让前台补测提前停在可继续处理的初态。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-FOCUS-01-activation-precondition.md`。

[同月目录](INDEX.md)

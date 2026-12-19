---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-09-coupled-test-preconditions.md"]
---

# CAMPAIGN-MODEL-09：菜单取证耦合了无关的输入初态门槛

原始问题快照 `CAMPAIGN-MODEL-09-coupled-test-preconditions`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已调整并验证编排修正。归因：协调者测试设计，非已确认SDK功能缺陷。

Menu06因先前QA打开electron标签，旧README实际editor未挂载而core0。Menu07已正确恢复原README，核实真实32字及Commit21字；focus后仅caret报告[0,0)变[21,21)、文字未变，但Root方案要求选区相同，执行者按指令停止，Menu仍0。两个场景都不证明菜单点击或focus实现失败。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-09-coupled-test-preconditions.md`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/CI-OBSERVATION-CONTRACT-01-existing-baseline-assertions.md"]
---

# CI-OBSERVATION-CONTRACT-01：旧基线存在观察合同断言失败

原始问题快照 `CI-OBSERVATION-CONTRACT-01-existing-baseline-assertions`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修正测试合同并合入51f8d80a；不计真实应用缺陷修复。

公共UI寿命修复的扩大回归暴露9个子用例：integration/sdk/test_control_semantics的partial action catalogue 8个字典断言，以及MCP v6_observations的1个菜单full/diff断言。作者已临时恢复430a的3个生产文件，复现相同9项，再恢复修复；未修改这些期望。不能将它们作为本次新退化，也不能直接认定误报或静默忽略。


来源 `cua_issues:historical/source-records/cua-dataset/CI-OBSERVATION-CONTRACT-01-existing-baseline-assertions.md`。

[同月目录](INDEX.md)

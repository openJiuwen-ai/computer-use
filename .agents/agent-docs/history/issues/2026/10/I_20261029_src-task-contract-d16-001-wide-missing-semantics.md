---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-001-wide-missing-semantics.md"]
---

# TASK-CONTRACT-D16-001-wide-missing-semantics：未回答题目的布尔表示尚未定义

原始问题快照 `TASK-CONTRACT-D16-001-wide-missing-semantics`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已验证解决（未来版本合同）；新版本独立任务复验通过，旧运行不追溯改判。

协调者 2026-10-29 明确未来版本保留未回答与明确未选的区别：原题未回答时，该题各 option 保留 NA（CSV 空字段）；有答案时选中 TRUE、未选 FALSE。这是对原歧义的新明确设计，不能追溯证明旧 9 格通过。选定未来合同提案 以最新 schema 修订后的源 hash 为基线，包含 instruction、success／verification 及宽表 reset／输出列表的一致修订。最小回归 覆盖缺失与已回答未选的区别、真实 prepare 提示完整性及数字答案隔离；修订前 exit 1、候选 exit 0。未执行 GUI。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-001-wide-missing-semantics.md`。

[同月目录](INDEX.md)

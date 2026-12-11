---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/NATIVE-TEST-CONTRACT-01-editing-qualification-insert.md"]
---

# NATIVE-TEST-CONTRACT-01：插入资格的旧原生测试断言

原始问题快照 `NATIVE-TEST-CONTRACT-01-editing-qualification-insert`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

归属：测试合同失配。状态：已随 73d91630 合入；原生、全量回归及独立审查通过。

Audacity修复的首轮Native基线先被旧qualificationRequests挡住：它要求editingQualificationContract=v1的insert请求被拒绝。现有协议说明、native-begin-requests合法fixture及独立NativeKeyboardInsertionEligibilityTests均支持该组合。此失败发生在Speed新机制用例之前。


来源 `cua_issues:historical/source-records/cua-dataset/NATIVE-TEST-CONTRACT-01-editing-qualification-insert.md`。

[同月目录](INDEX.md)

---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/TEST-PROVIDER-01-range-loss-editable-capability.md"]
---

# TEST-PROVIDER-01：受控范围恢复应用未提供可用AXEditable事实

原始问题快照 `TEST-PROVIDER-01-range-loss-editable-capability`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修正并验证（测试工装；真实AXEditable值查询由Cell处理，第二版恢复分支已覆盖）。

唯一正常Element.typeText(30, replace=True)在范围setter／正文前被拒；inputContext没有primitive，原AXEditable查询unsupported(-25205)，值和选中文字setter声明false。Target20与两个保护字段未变、fault未触发，不能据此判定原OpenSCAD修复失败或恢复已覆盖。


来源 `cua_issues:historical/source-records/cua-dataset/TEST-PROVIDER-01-range-loss-editable-capability.md`。

[同月目录](INDEX.md)

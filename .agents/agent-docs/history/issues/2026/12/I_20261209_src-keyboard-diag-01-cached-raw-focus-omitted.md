---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-KEYBOARD-DIAG-01-cached-raw-focus-omitted.md"]
---

# [macOS] MACOS-KEYBOARD-DIAG-01：失败取证丢失已缓存的 raw focus 对象

原始问题快照 `MACOS-KEYBOARD-DIAG-01-cached-raw-focus-omitted`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：诊断机制已修复并通过真实故障／反例合同及4ace真实GUI partial取证；独立输入问题 AUDIT-PROCESS-L04 未关闭。25fe早先green／refusal0不覆盖失败路径，追加4ace现已覆盖；不把诊断修复当成输入修复。

L04 的 3de／e57e019 真实部分输入中，NativeReceiverSnapshot 保留了 known raw focus（同次 hash 1668276362、local AXFocused=false），正确地不把它提升为 usable focus。原 NativeKeyboardRefusalDetails.Pending 却只保存 usable focus=nil，随后默认关闭的后失败取证无法查询这个已经缓存且被拒绝的精确对象。缺陷属于默认off失败取证单元，不说明输入守卫或应用焦点迁移本身错误。后来 application focus 指向 t2 的纯查询不能倒填原失败对象身份或角色。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-KEYBOARD-DIAG-01-cached-raw-focus-omitted.md`。

[同月目录](INDEX.md)

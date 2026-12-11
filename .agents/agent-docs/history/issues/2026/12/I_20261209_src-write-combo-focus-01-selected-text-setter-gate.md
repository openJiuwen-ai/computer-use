---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-COMBO-FOCUS-01-selected-text-setter-gate.md"]
---

# WRITE-COMBO-FOCUS-01：Combo聚焦准备错误依赖文本替换setter

原始问题快照 `WRITE-COMBO-FOCUS-01-selected-text-setter-gate`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证，Root f19b1525。仅关闭焦点准备缺陷，原KDENLIVE-INPUT-04插入问题继续开放。

原Name是AXComboBox、可请求聚焦，但SelectedText setter=false使旧NativePointerFocusUnit不提供pointer准备；旧AXFocused setter返回0后实际仍OK。聚焦与替换选中文本是不同意图，focus不应以替换能力作为普遍条件。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-COMBO-FOCUS-01-selected-text-setter-gate.md`。

[同月目录](INDEX.md)

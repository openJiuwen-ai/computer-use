---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/ANKI-HIT-01-options-save-center.md"]
---

# ANKI-HIT-01 — Options Save原元素center未证命中

原始问题快照 `ANKI-HIT-01-options-save-center`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并验证当前原Save元素首效，作者 e19586d8（基Rootd601），已合入 Root 3479b17a 并安装4e346组合签名App；同原待保存初态一次点击关闭Options，重开确认21持久保存、相邻200不变。

063同请求先1688.click和replace20均dispatched，末1668Save.click因native center notconfirmed hit被none拒绝；末app.read没运行。064观察恢复值，065正常Save快捷键派发，随后read stale节点错误；066重新选择App确认原新卡限制已恢复和正确deck结果。不得将063早先两次已派发倒退为none，也不把Save none拒绝当真实保存失败全案。


来源 `cua_issues:historical/source-records/cua-dataset/ANKI-HIT-01-options-save-center.md`。

[同月目录](INDEX.md)

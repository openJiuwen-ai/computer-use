---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-QUERY-01-unsupported-writable-marker.md"]
---

# RUNNER-QUERY-01：只读模板请求未支持的settable marker

原始问题快照 `RUNNER-QUERY-01-unsupported-writable-marker`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修正并真实查询验证。归属：模型／诊断材料，不是应用能力阴性。

Caps02的Folder首次read query被ValidateNativeNodeProfile拒绝，invalid native AX attribute name；没有能力事实，Name未查，输入0。原模板14字段中settable.AXSelectedTextRange未在当前AXAttributeProfile.field／NativeFactCollector.writableFields中支持，其他三个settable marker合法。AST与Python接口检查没有验证原生查询合同。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-QUERY-01-unsupported-writable-marker.md`。

[同月目录](INDEX.md)

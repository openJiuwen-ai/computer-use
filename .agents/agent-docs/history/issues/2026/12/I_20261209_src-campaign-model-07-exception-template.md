---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-07-exception-template.md"]
---

# CAMPAIGN-MODEL-07：取证模板的异常字段拼写错误

原始问题快照 `CAMPAIGN-MODEL-07-exception-template`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证，执行前拦截。模型／脚本问题，不是SDK缺陷。

协调者新写Prusa取证core模板时，三处将异常类型写为 type(error)._name()，会在原输入／post／gate错误时再抛AttributeError，丢失异常记录。语法检查未检出，manager最终预检发现后阻止claim；错误版本未执行GUI。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-07-exception-template.md`。

[同月目录](INDEX.md)

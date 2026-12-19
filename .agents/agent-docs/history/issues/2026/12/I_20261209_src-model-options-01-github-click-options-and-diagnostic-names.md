---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-OPTIONS-01-github-click-options-and-diagnostic-names.md"]
---

# MODEL-OPTIONS-01：点击选项类型与诊断变量误用

原始问题快照 `MODEL-OPTIONS-01-github-click-options-and-diagnostic-names`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：点击选项已在原运行纠正；诊断变量误读作为模型问题保留，不是已证SDK缺陷。

D13-031 的013先点击分支按钮已派发，随后将字典当 ClickOption 被拒，不能把整个cell都记为未执行或重放前半步。014改为 ClickOption(button='right') 后才是正确元素右键；其命中拒绝由 GITHUB-ELEMENT-01 单独跟踪。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-OPTIONS-01-github-click-options-and-diagnostic-names.md`。

[同月目录](INDEX.md)

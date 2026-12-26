---
topics: ["foreground"]
relations:
  follows: ["I_20261017_cua-0003"]
sources: ["cua_issues:issues/CUA-0003/diagnosis.md"]
---

# [macOS] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交 · 定位

CUA-0003 的定位。编目日期 2026-10-18 采用来源登记日期。

目标公开2654／内部t2694为AXTextField，AXValue可写、AXFocused可写、AXSelectedText不可写。字段本地AXFocused=false，应用报告的t2625为AXSplitGroup、AXFocused=true。

execution323：id940原生focus、id950键盘后台准备都失败后，id960走native_value_replace/object，设置AXValue并回读确认B2:B6。verified只证明当时属性相等，不证明编辑回调或提交。

execution324：Element Return仅有key_sequence、pending receiver。id991后台native element focus；id1001前台激活＋native element focus，两次都notDispatched、preparationUnavailable。之后foregroundSurface／keyboardSurface匹配、windowRoute=yes，receiver仍no。没有Return或pointerFocus派发，所以不是缺前台权限或多余点击导致已提交。

来源 `cua_issues:issues/CUA-0003/diagnosis.md`。

[原记录 · \[macOS\] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交](I_20261017_cua-0003.md) · [同月目录](INDEX.md)

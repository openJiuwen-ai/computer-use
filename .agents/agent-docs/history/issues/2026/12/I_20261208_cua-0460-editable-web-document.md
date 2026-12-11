---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_cua-0460"]
sources: ["cua_issues:issues/CUA-0460/editable-web-document.md"]
---

# [macOS] 已确认的局部 Web 文本编辑器拒绝定向 Unicode 输入，定向粘贴成功 · 后续记录

CUA-0460 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，批次 os-omni-macos-2026-12-03。Quick Open 的窗口和元素输入均一次保留完整 run_quer。日历事件的描述区是独立可编辑 Web 文档；原窗口输入曾在派发前拒绝，现在一次完成，保存、退出后独立数据库仅有一个指定事件，DESCRIPTION 为 Approve Q3 budget。 第二个触发条件是原焦点自身声明为可编辑祖先，且允许写值、写选中文字。外层网页缺少这些条件。修复版本 8989b9ed2897882c3b8199d2698a49d8f0adca4d。

驱动、原调用和保存后的数据库记录

来源 `cua_issues:issues/CUA-0460/editable-web-document.md`。

[原记录 · \[macOS\] 已确认的局部 Web 文本编辑器拒绝定向 Unicode 输入，定向粘贴成功](I_20261208_cua-0460.md) · [同月目录](INDEX.md)

---
topics: ["preview"]
relations:
  follows: ["I_20261017_cua-0006"]
sources: ["cua_issues:windows/issues/CUA-0006/diagnosis.md"]
---

# [Windows] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行 · 定位

CUA-0006 的定位。编目日期 2026-10-18 采用来源登记日期。

事实：截图004中Rich editor实际两行。011的Element.read和readText来自同次捕获，原文是第一行CR第二行emojiCR，公共阅读预览保留CR转义并折成单行。650行长文也以CR为分隔，13页拼接保留全部行号和emoji，排除了正文来源丢失。

公共Python src/computer_use/observation/render.py：documentText显示块分支以包含LF或存在省略作为textBlock条件；textBlock内部body调用value.split("\n")。未省略的CR-only正文不进入段落块；长文虽进入段落块仍只有一个CR-only字符串，field再把CR转义。两种表现同一原因。

确认边界：本机提供方实际返回的CR没有丢失；缺陷位于展示组织，不能改原生采集或readText为删除CR的“修复”。本轮没有推断所有控制字符都是段落，不建议全局str.splitlines后不留证据地改原文。

来源 `cua_issues:windows/issues/CUA-0006/diagnosis.md`。

[原记录 · \[Windows\] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行](I_20261017_cua-0006.md) · [同月目录](INDEX.md)

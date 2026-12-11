---
topics: ["project-evolution"]
relations:
  follows: ["I_20261017_cua-0003-14754120d"]
sources: ["cua_issues:windows/issues/CUA-0003/issue.md#L54", "cua_issues:windows/issues/CUA-0003/issue.md#L56"]
---

# [Windows] WinForms DateTimePicker 经托管 MSAA 代理声明可写，但日期替换正常返回而不改变日期 · 调查与处置补记

原卡 `CUA-0003` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据与验收

原段落标明的日期。

优化端处理决定：建议接受本机该 WinForms Pane 提供方的直接 Value setter 限制，采用已三新进程实测的视觉字段编辑；范围限 yyyy-MM-dd HH:mm 的普通及 ShowUpDown 样式，不扩大成通用 Pane 替换。现交测试端按 C6 源码独立复核，status=verifying；只有兜底及范围复核通过后才能以 accepted_limitation 关闭，当前 resolution / fixed_version 仍 null，不记为机制修复。

原件 `cua_issues:windows/issues/CUA-0003/issue.md#L54`。

## 接受限定提供方限制（2026-10-18）

原段落标明的日期。

用户已授权本会话验收，并接受应用需要截图／鼠标兜底的范围。复核此前三个新夹具／重置中的完整日期时间编辑、闰日与月末应用 Value 和 guard，接受限定 WinForms Pane、yyyy-MM-dd HH:mm 及已验证 ShowUpDown 邻居的视觉字段编辑。直接 Value setter 未修复，不扩展到其他格式或后台编辑；需正常可交互前台，CUA-0009 仍是独立阻塞。本批复核既有版本证据，未冒称 C6 重新执行三次日期编辑。详见 verification.md。

原件 `cua_issues:windows/issues/CUA-0003/issue.md#L56`。

[原记录 · \[Windows\] WinForms DateTimePicker 经托管 MSAA 代理声明可写，但日期替…](I_20261017_cua-0003-14754120d.md) · [同月目录](INDEX.md)

---
topics: ["window-observation"]
relations:
  follows: ["I_20261019_cua-0016-0289f7439"]
sources: ["cua_issues:windows/issues/CUA-0016/issue.md#L36", "cua_issues:windows/issues/CUA-0016/issue.md#L38", "cua_issues:windows/issues/CUA-0016/issue.md#L40", "cua_issues:windows/issues/CUA-0016/issue.md#L42", "cua_issues:windows/issues/CUA-0016/issue.md#L44"]
---

# [Windows] 富文本正文读取缺少原生行范围，无法辨别可见空白行 · 调查与处置补记

原卡 `CUA-0016` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 证据与验收要求

原段落标明的日期。

同会话测试端发现并分诊；未修改 C9 产品源码处理本项，不宣称 GA。

原件 `cua_issues:windows/issues/CUA-0016/issue.md#L36`。

## 证据与验收要求

原段落标明的日期。

后续：已完成一份独立本地 Chromium 提供方的正确夹紧范围对照，证明26 UTF-16 原文与四个原生行范围并存，见 新增证据。C10 只处理另一个正文初始化问题，没有实现本项行语义；Outlook 三轮及末段仍未补齐，保持 diagnosing。

原件 `cua_issues:windows/issues/CUA-0016/issue.md#L38`。

## 证据与验收要求

原段落标明的日期。

C12 优化阶段：原型已通过公开Element.read返回四个原生范围，原始readText仍是26单位；受控原生提供方八项边界（夹紧、重复、间隙、较大单位、空文档、上限、正文变化、慢字段）通过，邻接文本读取及Select／focus／scroll计数为0。确认缺口是未并列暴露系统的阅读单位，不能用改写原文修复；UIA端点间的标记间隙不等于UTF-16缺字。进入fixing／confirmed，保留原生提供方实际单位回退、Outlook末段及正式三轮的不确定性。此处是原型进展，不是冻结验收或GA结论。

原件 `cua_issues:windows/issues/CUA-0016/issue.md#L40`。

## 证据与验收要求

原段落标明的日期。

C12冻结时：C12-native-line-reading-20261019，277个核心文件及10个附加文件，驱动 e17fc47e98c02071b68b06301e78cf01ab595d57d13b37989f75039b10bead5c。同一会话按授权进入verifying；原生八项通过后继续真实应用及全量回归，没有提前关闭。

原件 `cua_issues:windows/issues/CUA-0016/issue.md#L42`。

## 证据与验收要求

原段落标明的日期。

C12正式验收后：closed／fixed。原生八项、独立浏览器及Outlook各三轮、面试邮件与腾讯会议回归通过；全量1731项（1655通过、76跳过、0失败），冻结源码／夹具／驱动／Git差异未变。根因归属由初始provider_compatibility调整为toolkit，题名按已确认的读取组织缺口明确；不将原生紧凑字符串本身判成提供方违约。错误、重试边界、Codex两次accessibility=null及未覆盖范围见验证记录、对照和最终证据。整体GA及GameInput等其他问题仍未闭环。

原件 `cua_issues:windows/issues/CUA-0016/issue.md#L44`。

[原记录 · \[Windows\] 富文本正文读取缺少原生行范围，无法辨别可见空白行](I_20261019_cua-0016-0289f7439.md) · [同月目录](INDEX.md)

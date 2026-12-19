---
topics: ["window-observation", "agent-integration"]
relations:
  follows: ["I_20261126_cua-0049-win-banner-esc-idle"]
sources: ["cua_issues:windows/issues/CUA-0049/issue.md#L36", "cua_issues:windows/issues/CUA-0049/issue.md#L40"]
---

# [Windows] Windows MCP 调用间空档按 Esc 无法关闭活动横幅 · 调查与处置补记

原卡 `CUA-0049` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

f456c6ae 原生接受 idle Esc，宿主清除横幅；新调用存在时忽略延迟 idle 通知。

原件 `cua_issues:windows/issues/CUA-0049/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

提交记录本地红绿回归同时覆盖新调用竞态。

原件 `cua_issues:windows/issues/CUA-0049/issue.md#L40`。

[原记录 · \[Windows\] Windows MCP 调用间空档按 Esc 无法关闭活动横幅](I_20261126_cua-0049-win-banner-esc-idle.md) · [同月目录](INDEX.md)

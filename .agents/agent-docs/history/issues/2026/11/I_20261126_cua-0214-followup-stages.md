---
topics: ["performance"]
relations:
  follows: ["I_20261121_cua-0214-close-timeout-retained-final-peek"]
sources: ["cua_issues:issues/CUA-0214/issue.md#L36", "cua_issues:issues/CUA-0214/issue.md#L40"]
---

# [macOS] 关窗后事件等待或触发的查询超时省略已预留最终复查 · 调查与处置补记

原卡 `CUA-0214` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

同原会话有剩余预算时把这两类超时当成未知，按原约定最终复查一次，无重发

原件 `cua_issues:issues/CUA-0214/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

Python/原生截止红绿，真实旧 426.69 ms 等待无末次查询

原件 `cua_issues:issues/CUA-0214/issue.md#L40`。

[原记录 · \[macOS\] 关窗后事件等待或触发的查询超时省略已预留最终复查](I_20261121_cua-0214-close-timeout-retained-final-peek.md) · [同月目录](INDEX.md)

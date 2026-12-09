---
topics: ["action-receipts", "performance"]
relations:
  follows: ["I_20261121_cua-0224-postwrite-large-tree-latency"]
sources: ["cua_issues:issues/CUA-0224/issue.md#L36", "cua_issues:issues/CUA-0224/issue.md#L40"]
---

# [macOS] 完全遮挡大树迟发字段回执超过一秒性能目标 · 调查与处置补记

原卡 `CUA-0224` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

已有目录、分支与诊断优化，以及同源 Release 调优，保留实机分段

原件 `cua_issues:issues/CUA-0224/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

P142 约 1428 ms；P150 同源 Release 772.719 ms、Debug 1102.226 ms，原字段均可停流后立即续读

原件 `cua_issues:issues/CUA-0224/issue.md#L40`。

[原记录 · \[macOS\] 完全遮挡大树迟发字段回执超过一秒性能目标](I_20261121_cua-0224-postwrite-large-tree-latency.md) · [同月目录](INDEX.md)

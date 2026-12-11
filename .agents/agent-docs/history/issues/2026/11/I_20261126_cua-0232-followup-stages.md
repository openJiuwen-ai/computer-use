---
topics: ["target-binding", "input-routing"]
relations:
  follows: ["I_20261121_cua-0232-wheel-exposed-receiver"]
sources: ["cua_issues:issues/CUA-0232/issue.md#L36", "cua_issues:issues/CUA-0232/issue.md#L40"]
---

# [macOS] Chromium 原内层滚动被覆盖中心或布局改动误拒 · 调查与处置补记

原卡 `CUA-0232` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

在原容器内确认露出命中，同调用仅在首命令零派发且条件变化后重取。

原件 `cua_issues:issues/CUA-0232/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

P191 窄口与常规一次 84→169；P192 首命令 preconditionChanged 零派发后同次一枚可信 wheel，静态窄口绿，完全覆盖零枚。

原件 `cua_issues:issues/CUA-0232/issue.md#L40`。

[原记录 · \[macOS\] Chromium 原内层滚动被覆盖中心或布局改动误拒](I_20261121_cua-0232-wheel-exposed-receiver.md) · [同月目录](INDEX.md)

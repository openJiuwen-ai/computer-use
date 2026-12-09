---
topics: ["window-observation"]
relations:
  follows: ["I_20261121_cua-0162-tracking-late-natural-exit"]
sources: ["cua_issues:issues/CUA-0162/issue.md#L36", "cua_issues:issues/CUA-0162/issue.md#L40", "cua_issues:issues/CUA-0162/issue.md#L48"]
---

# [macOS] 窗口监听迟建漏掉实际有编号的自然退出 · 调查与处置补记

原卡 `CUA-0162` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

确切初始真实命中后核对来源和当前真实离开，过滤早于初采样的排队包

原件 `cua_issues:issues/CUA-0162/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

自有 Chromium 旧无配对，新已见可信移动，关闭节流的相邻样本成功缩放

原件 `cua_issues:issues/CUA-0162/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

监听建立在真实进入后会丢失已证实原窗的第一次离开

真实 WindowServer 退出有非零编号，原窗后续取不到结构区

指针已真实命中原 WID 后安装监听，同位置因遮盖离开

原机制只接受完整入/出，因此缺失在监听前发生的合法进入

原件 `cua_issues:issues/CUA-0162/issue.md#L48`。

[原记录 · \[macOS\] 窗口监听迟建漏掉实际有编号的自然退出](I_20261121_cua-0162-tracking-late-natural-exit.md) · [同月目录](INDEX.md)

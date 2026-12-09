---
topics: ["project-evolution"]
relations:
  follows: ["I_20261121_cua-0244-mac-close-offscreen-retirement"]
sources: ["cua_issues:issues/CUA-0244/issue.md#L36", "cua_issues:issues/CUA-0244/issue.md#L40", "cua_issues:issues/CUA-0244/issue.md#L48"]
---

# [macOS] AppKit 离屏关闭后原 WID 最终退役未知 · 调查与处置补记

原卡 `CUA-0244` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

保留部分证据及旧对象未知状态

原件 `cua_issues:issues/CUA-0244/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

真实原文档关闭与兄弟继续可读已验证

原件 `cua_issues:issues/CUA-0244/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

后台关闭成功后原 AppKit 窗口/WID 仍存续

原文档确实关闭，但目录或对象仍离屏存续。

原 NSDocument 精确 App.close_window，观察同 WID 与兄弟。

文档关闭回调与 native object/WindowServer 资源寿命相互独立。

原件 `cua_issues:issues/CUA-0244/issue.md#L48`。

[原记录 · \[macOS\] AppKit 离屏关闭后原 WID 最终退役未知](I_20261121_cua-0244-mac-close-offscreen-retirement.md) · [同月目录](INDEX.md)

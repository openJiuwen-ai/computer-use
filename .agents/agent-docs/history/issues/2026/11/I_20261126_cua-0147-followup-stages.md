---
topics: ["target-binding"]
relations:
  follows: ["I_20261121_cua-0147-chromium-double-click-delayed-receiver"]
sources: ["cua_issues:issues/CUA-0147/issue.md#L36", "cua_issues:issues/CUA-0147/issue.md#L40", "cua_issues:issues/CUA-0147/issue.md#L48", "cua_issues:issues/CUA-0147/issue.md#L80"]
---

# [macOS] Chromium 慢首击同框换钮后第二按错投 · 调查与处置补记

原卡 `CUA-0147` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

延迟预算调整改善 425 ms 有机会发布状态的部分场景

原件 `cua_issues:issues/CUA-0147/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

650 ms 两臂都发第二按，保留臂正常，覆盖臂实际错投。事后浏览器追踪可对齐时序

原件 `cua_issues:issues/CUA-0147/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

Chromium 首击后延迟换接收者导致双击错投

首对到原控件，第二按及 dblclick 到同框覆盖控件

自有无子项同框按钮首击处理约 650 ms 后出现覆盖，公开元素双击

跨进程 AX 同点可能返回旧对象，完整原 NSWindow 按放和相同几何不能担保实际 DOM 接收者

原件 `cua_issues:issues/CUA-0147/issue.md#L48`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

Chromium 同框覆盖夺取第二按和双击

两个原生按放发往确切 WID，第二按与 dblclick 仍击中覆盖按钮。

首击同步处理后换入同坐标 cover，对照保持原目标；另用安装版 Codex 复现。

Blink 每次按下重新命中，按本组目标派发双击。内部 kClicked 未映射为 macOS 普通原生通知。

原件 `cua_issues:issues/CUA-0147/issue.md#L80`。

[原记录 · \[macOS\] Chromium 慢首击同框换钮后第二按错投](I_20261121_cua-0147-chromium-double-click-delayed-receiver.md) · [同月目录](INDEX.md)

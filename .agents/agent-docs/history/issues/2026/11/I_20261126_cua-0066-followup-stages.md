---
topics: ["input-routing"]
relations:
  follows: ["I_20261121_cua-0066-canvas-held-left-button-state"]
sources: ["cua_issues:issues/CUA-0066/issue.md#L36", "cua_issues:issues/CUA-0066/issue.md#L40", "cua_issues:issues/CUA-0066/issue.md#L48", "cua_issues:issues/CUA-0066/issue.md#L80"]
---

# [macOS] Chromium 定向拖动缺持续左键位 · 调查与处置补记

原卡 `CUA-0066` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

无目标范围内的生产能力

原件 `cua_issues:issues/CUA-0066/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

严格臂一按九拖一放，可信 rawupdate 和合并 move 的 buttons 均 0，维持 70×60；相邻仅活跃指针臂一次到 108×78

原件 `cua_issues:issues/CUA-0066/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

窗口定向拖拽的连续移动在 Chromium 报 buttons=0

严格依赖持续左键状态的手柄不能提交，尽管有正确按放和运动。

使用自有严格 Chromium 接收器调用普通 App.drag，比较同指针但检查持键位的场景。

普通定向报文与真正事件源持续持键状态不同，设置压力、事件号或位置不能补足。

原件 `cua_issues:issues/CUA-0066/issue.md#L48`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

Canvas 有手柄和首按时持续按住移动仍缺页面消费

原手柄可信首按和页面终点释放可见，缩放器仍未收到匹配的按住移动

先取得真实初始手柄，然后一次普通定向拖动，独立比较 DOM 阶段和尺寸

首移就绪不能证明持续按键位及按住移动进入页面；缺完整消费者证据

原件 `cua_issues:issues/CUA-0066/issue.md#L80`。

[原记录 · \[macOS\] Chromium 定向拖动缺持续左键位](I_20261121_cua-0066-canvas-held-left-button-state.md) · [同月目录](INDEX.md)

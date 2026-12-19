---
topics: ["input-routing"]
relations:
  related: ["I_20261121_cua-0065-canvas-cold-first-move", "I_20261124_cua-0307-canvas-directed-resize"]
sources: ["cua_issues:issues/CUA-0066/issue.md"]
---

# [macOS] Chromium 定向拖动缺持续左键位

原问题号 `CUA-0066`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

首按命中真实手柄、拖移到达页面，要求 buttons & 1 的控件仍不缩放

严格依赖持续左键状态的手柄不能提交，尽管有正确按放和运动。

原手柄可信首按和页面终点释放可见，缩放器仍未收到匹配的按住移动


## 原记录的归因与证据

Mac Chromium 取 AppKit 类级 pressedMouseButtons 构造 Web 修饰位；事件自身压力为 1，类级状态仍 0

普通定向报文与真正事件源持续持键状态不同，设置压力、事件号或位置不能补足。


## 证据范围

覆盖第三方严格接收器，并与原版冷态首移分开验


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0066/issue.md`。

[相关 · \[macOS\] 原版 Canvas 全遮挡冷态首移到窗后未进页面](I_20261121_cua-0065-canvas-cold-first-move.md) · [相关 · \[macOS\] Obsidian 遮挡 Canvas 的定向拖拽派发后尺寸错误](I_20261124_cua-0307-canvas-directed-resize.md) · [同月目录](INDEX.md)

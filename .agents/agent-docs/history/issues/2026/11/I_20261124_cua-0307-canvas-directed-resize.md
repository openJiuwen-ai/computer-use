---
topics: ["input-routing"]
relations:
  related: ["I_20261121_cua-0065-canvas-cold-first-move", "I_20261121_cua-0066-canvas-held-left-button-state"]
sources: ["cua_issues:issues/CUA-0307/issue.md"]
---

# [macOS] Obsidian 遮挡 Canvas 的定向拖拽派发后尺寸错误

原问题号 `CUA-0307`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-24。

## 现象与触发条件

本地 3/5，失败落盘 320×140 与 340×220，目标 320×220。


## 原记录的归因与证据

缺 Obsidian 侧手柄命中和接收事件，原因介于按下前热点、缩放换算、指针跟踪及送达。


## 证据范围

检查两轴、外部指针及前台变化，隔离是否必须置前。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0307/issue.md`。

[相关 · \[macOS\] 原版 Canvas 全遮挡冷态首移到窗后未进页面](I_20261121_cua-0065-canvas-cold-first-move.md) · [相关 · \[macOS\] Chromium 定向拖动缺持续左键位](I_20261121_cua-0066-canvas-held-left-button-state.md) · [同月目录](INDEX.md)

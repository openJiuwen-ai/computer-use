---
topics: ["project-evolution"]
relations:
  related: ["I_20261121_cua-0066-canvas-held-left-button-state", "I_20261121_cua-0300-canvas-hidden-raf-stalled", "I_20261124_cua-0307-canvas-directed-resize"]
sources: ["cua_issues:issues/CUA-0065/issue.md"]
---

# [macOS] 原版 Canvas 全遮挡冷态首移到窗后未进页面

原问题号 `CUA-0065`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

普通首次缩放前原卡没有手柄

原 WID 收到定向移动与按放，但首按前原卡无手柄，文件尺寸不变。

公开原拖动可派发但原卡不缩放，可能首按时还没有手柄


## 原记录的归因与证据

原定向无键移动到 NSWindow，原内容视图无可信首移。真实跟踪号历史的阳性与该初态不同。诊断 CDP 能在应用启动绑定文档后建立首移，绘制继续受调度约束

AppKit 收到移动不代表 Chromium 网页消费。自有夹具验证键态和普通移动许可，或带有效结构号的入区可产生首移。完全遮挡的原窗尚未取得实时跟踪号。


## 证据范围

找到同原对象的首移及角点接收证据，原版双向验证持久尺寸、邻卡、重开、桌面影响


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0065/issue.md`。

[相关 · \[macOS\] Chromium 定向拖动缺持续左键位](I_20261121_cua-0066-canvas-held-left-button-state.md) · [相关 · \[macOS\] Canvas 冷隐藏画板在可信首移后仍卡在手柄绘制回调](I_20261121_cua-0300-canvas-hidden-raf-stalled.md) · [相关 · \[macOS\] Obsidian 遮挡 Canvas 的定向拖拽派发后尺寸错误](I_20261124_cua-0307-canvas-directed-resize.md) · [同月目录](INDEX.md)

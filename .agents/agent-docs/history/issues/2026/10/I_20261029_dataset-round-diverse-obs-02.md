---
topics: ["window-observation"]
relations:
  related: ["I_20261209_src-diverse-obs-02-desktop-caption-conflict"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-34"]
---

# [macOS] 批次复盘 · 已知仅供观察的桌面截图仍提示使用其坐标

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已修复待实机复验，native重构建／签名／协议机制及新candidate封包通过，待实机验收；D01-002正式任务完成仍保留本交付缺陷。仅离线调查，没有改源码、native、冻结包或批次事件；与DIVERSE-READ-01应用生命周期发现问题分别追踪。

状态依据 · 同次 capture 负向 coordinateInputIssue 贯穿 native/协议/图片/caption，抑制错误坐标推荐；fake-native MCP 链保留图交付及 guard 无派发拒绝。

余项 · 封包/握手不等于真实不稳定捕获验收；任务 pass 不关闭本缺陷。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-34`。

[相关 · DIVERSE-OBS-02：已知仅供观察的桌面截图仍提示使用其坐标](../12/I_20261209_src-diverse-obs-02-desktop-caption-conflict.md) · [同月目录](INDEX.md)

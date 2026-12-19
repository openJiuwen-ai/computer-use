---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-calib-write-05-numbers-chart-label-reference"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-20"]
---

# [macOS] 批次复盘 · Numbers 图表类别引用的元素点击失败

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因。D07-021 类别标签引用 text 元素 click 返回无可用投递、无派发；截图坐标点击打开编辑器，输入引用成功。图表还残留表头 Month 类别及两个未命名序列，精确三月点值未单独确认，任务部分完成。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-59060.jsonl。

状态依据 · target 是类别引用 text、非旁边标签；hit 为另一对象，无合法路线/execute。坐标可开 editor，但与原 text/子图像/editor 的确证关系缺失。

余项 · 需要原 frame/activationPoint/hit/parent 对照；坐标补救不授权放宽命中。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-20`。

[相关 · CALIB-WRITE-05 Numbers 图表类别引用的元素点击失败](../11/I_20261104_src-calib-write-05-numbers-chart-label-reference.md) · [同月目录](INDEX.md)

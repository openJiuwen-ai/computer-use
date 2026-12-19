---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-MODEL-04-chart-observation.md"]
---

# CALIB-MODEL-04 图表操作中的模型寻址错误

原始问题快照 `CALIB-MODEL-04-chart-observation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：待归因。D07-021 初次错误坐标双击未打开标题，之后对无文本编辑语义的标题节点 typeText 被拒（无派发），观察新截图后正确双击标题并输入；旧坐标轴引用过期被拒（无派发），重读后选用新引用；同次调用 read(image) 后立即坐标点击被拒（图像尚未交付模型，无派发），下一调用依据已交付截图点击。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-59060.jsonl。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-MODEL-04-chart-observation.md`。

[同月目录](INDEX.md)

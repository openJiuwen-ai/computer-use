---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#18"]
---

# D11-075 原题未通过 · 活动相机已设置，但主体靠左下边缘，600 秒终止时未生成 PNG，公开提示也未给 1280×720

200 项回放的历史复盘。按来源文件或批次日期登记。

活动相机已设置，但主体靠左下边缘，600 秒终止时未生成 PNG，公开提示也未给 1280×720

C1 未过 输出 [本机路径] 存在且为 1280x720。

C2 未过 相机视图中长方体完整位于画面内且主体中心落在中心安全框附近。

确认 SDK 的普通点击有可测准备/复核开销，单次完整调用约 9–11 秒，原生事件投递仅毫秒量级。ec5d035 未合入。定向菜单停在准备，后续显式全局同点能展开，具体 readiness 条件未取证

来源 `cua_issues:historical/replay-200-original-runs.md#18`。

[同月目录](INDEX.md)

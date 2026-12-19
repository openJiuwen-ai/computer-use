---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D07-029-numbers-transpose-and-mixed-samples.zh-CN.md"]
---

# D07-029 Numbers 转置、菜单入口与观察采样

原始问题快照 `D07-029-numbers-transpose-and-mixed-samples.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

组合版本 aaf8a03 重放冻结原任务。原输入以实际 Numbers 重新确认，Sheet1 的 10×7 原表中 A1:C3 为 1–9，E1:G3 空白。模型退出 0。保存件和独立 AX 验证全 70 格，目标九格正确，源和隔离列保留。五次显式全局鼠标在前台 Numbers 的应用菜单，所有定向事件绑定原工作簿的窗口。评分按冻结的三个应用状态判据和独立范围均通过。模型最终逐格输入，原要求中的转置粘贴流程未完成。

请求 30 的实际定向拖拽包含鼠标按下、16 个样本和释放，路径 A1→C3 精确，系统真实光标没有移动。界面只选中 C3。D07-021 在另一份 Numbers 工作簿复现同类现象。当前证据只能证明派发和结果不同，定向 subtype 和相同坐标的真实鼠标对照单独执行。


来源 `cua_issues:historical/source-records/replay-200-20261108/D07-029-numbers-transpose-and-mixed-samples.zh-CN.md`。

[同月目录](INDEX.md)

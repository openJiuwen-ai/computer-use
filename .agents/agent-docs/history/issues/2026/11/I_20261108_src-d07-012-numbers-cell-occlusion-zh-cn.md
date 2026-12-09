---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D07-012-numbers-cell-occlusion.zh-CN.md"]
---

# D07-012 Numbers 单元格被另一应用浮层遮挡

原始问题快照 `D07-012-numbers-cell-occlusion.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务保存了准确的 percent.numbers。独立按地址读取 C2 至 C5，每格为 0.25，底部公式区分别显示 A2、A3、A4、A5 除以固定 $B$2。文件归档字节校验通过，原源值保持。操作范围失败，因为第 15 次调用的全局点击落在同一桌面上另一个 Calendar 事件浮层，展开了其日期详情。原生日志记录屏幕点 (290,188)，前台从 Numbers 35195 变为 Calendar 429。核验后清空自有副本目标四格、关闭其窗口，恢复同一 Calendar 事件的紧凑详情和 Finder 454。未观察到 Calendar 事件数据改动。 原生轨迹与独立公式截图 · 任务评分

更早的元素点击及窗口内坐标点击请求 30、62、141 都针对准确 Numbers 窗口。前两次借用前台后仍未派发点击，随后归还 Finder，真实鼠标未动。请求 141 在 Numbers 已报告前台时仍被拒绝。窗口图像是 Numbers 自己的合成内容，独立 Calendar 浮层位于真实屏幕该点之上。前台应用和物理点的接收者可能不同。产品当时没有记录足以精确判定哪个原生私有检查分支拒绝的逐点证据。 本轮范围和时间线


来源 `cua_issues:historical/source-records/replay-200-20261108/D07-012-numbers-cell-occlusion.zh-CN.md`。

[同月目录](INDEX.md)

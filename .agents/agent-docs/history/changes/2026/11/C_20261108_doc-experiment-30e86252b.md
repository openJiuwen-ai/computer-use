---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-a43b763/experiment.zh-CN.md"]
---

# 显式 HID 拖拽发包时序对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

实验提交 a43b7630fc2ef9ac5301e8c62824270688589ee9，基线 97bd5324e17e1fa0582d0e636e8454fca6d58b6f。两组使用同一个签名驱动。CU_EXPERIMENT_HID_DIRECTED_DRAG_CADENCE=0 或省略使用原节奏。=1 只在显式全局拖拽且恰有 61 个拖动样本时，将按下之后各样本及配对释放安排到上一轮 subtype 0 定向的实测微秒偏移。启动移动、按下、真实光标和按钮、事件字段及时间戳字段、起终点、派发前检查与释放逻辑沿用基线。提交留在实验分支。 实验差异 · 原始时序 · 运行包摘要 · 签名驱动摘要

基线真实 HID 对照的相邻拖动间隔中位数为 13.831 ms。复刻曲线的目标中位数为 20.634 ms。从按下开始，前四个拖动样本的目标偏移是 21.348、41.869、61.411 和 83.842 ms，配对释放的目标偏移为 1,290.409 ms。睡眠按单调时钟的绝对期限安排。是否实际复刻由原生 willCall 记录判定。 定向 subtype 实测对照

原件涉及 操作者命令。

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-a43b763/experiment.zh-CN.md`。 内容摘要 `41d6a9b2830ce6db`。

[同月目录](INDEX.md)

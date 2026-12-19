---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-5ee3734/worker01-s001/independent-subtype-comparison.zh-CN.md"]
---

# [macOS] AppKit 定向拖拽 subtype 实测对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 两组均加载签名实验版本 5ee3734，使用同一自有前台键窗 PID 43952 / CG 3198。每组的 Quartz 路径和 AX 焦点窗口命中均为 61 点。夹具两次 arm 都重置到 P1,P2,P3,P4，真实鼠标都在 (377,794)，左键未按下。图像摘要不同，但窗口几何和实际送出的全部屏幕坐标相同。所有轨迹都是 (131,670) → (131,159)，有一对按下与释放和 61 个拖动样本。定向另有入窗、移动预热各一个。 本轮状态 · 基线报告 · 普通鼠标报告 · 结构化重算及原件摘要

指标 · 定向 subtype 3 · 定向 subtype 0 · 原全局正对照

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-5ee3734/worker01-s001/independent-subtype-comparison.zh-CN.md`。 内容摘要 `0dcb6458d68d7df3`。

[同月目录](INDEX.md)

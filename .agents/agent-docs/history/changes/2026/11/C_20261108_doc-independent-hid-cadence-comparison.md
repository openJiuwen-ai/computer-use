---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-a43b763/independent-hid-cadence-comparison.zh-CN.md"]
---

# [macOS] AppKit 显式 HID 拖拽节奏实测对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 的两轮均使用同一签名实验驱动 a43b763，各运行一次显式 Computer.drag。因首轮会重排页面，第二轮使用同几何的新自有夹具，窗口分别为 PID 45683 / CG 3264 和 PID 45841 / CG 3277。两轮从 P1,P2,P3,P4 开始，沿相同的 (131,670) → (131,159) 屏幕路径，均独立核验了 61 个 Quartz 和 AX 命中。原生日志分别记录一次移动预热、一次按下、61 个拖动样本和一次配对释放。两轮与定向 subtype 0 的 63 个主要事件位置逐条相同。两个夹具进程均确认退出。 全局基线报告 · 全局复刻报告 · 独立重算及原件摘要

相邻拖动样本实际间隔中位数 · 20.634 ms · 13.847 ms · 20.922 ms

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-a43b763/independent-hid-cadence-comparison.zh-CN.md`。 内容摘要 `32ad83e0265c064b`。

[同月目录](INDEX.md)

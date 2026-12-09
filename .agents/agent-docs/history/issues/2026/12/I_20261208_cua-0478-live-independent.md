---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_cua-0478"]
sources: ["cua_issues:issues/CUA-0478/live-independent-windows.md"]
---

# [macOS] 合成多窗口图片时丢失原生已识别文字，公开视觉引用为零 · 后续记录

CUA-0478 的后续记录。编目日期 2026-12-08 采用来源登记日期。

发现与复验日期 2026-12-08，任务批次 os-omni-macos-2026-12-07。Blender 原帧中，主窗的 64 行原生 OCR 恢复为 61 个可操作引用，61 个中心全部指回原窗口。独立实窗将两个手绘窗口叠放，旧驱动有原生文字却交付零条，新驱动交付 NORTH SHORE，中心命中绘制它的子窗。 两个新进程在同一隔离客体显示相同卡片，系统 Vision 当次采集的识别条数可能波动。原任务留存帧以及逐点、逐像素对照见 Blender 原帧回放。

独立 AppKit 采集、文字来源与目标窗口

来源 `cua_issues:issues/CUA-0478/live-independent-windows.md`。

[原记录 · \[macOS\] 合成多窗口图片时丢失原生已识别文字，公开视觉引用为零](I_20261208_cua-0478.md) · [同月目录](INDEX.md)

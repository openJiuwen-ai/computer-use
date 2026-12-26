---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D15-042-savepanel-rendered-region.zh-CN.md"]
---

# D15-042 保存面板的图像覆盖与自动观察

原始问题快照 `D15-042-savepanel-rendered-region.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker02 实际执行使用 SDK e1dae3b68563f4fe409ead1fa571b1123e3ae889，驱动 SHA-256 a2f79a4f64b9794ed99aedab18e43f666caa3ce0ac9906bf2d18ab4e67acf6fe，系统 Darwin 26.5.2，禁止全局输入。任务最终成功导出。此处区分主面板未请求截图和已请求但截图内容缺失，两者分别可复现。执行版本 · 原生请求归档

9 打开 Export STL File，image-0007.png · req195 AX t196 的面板位置 (535,185)，370×204。req196 对 native Window 5、scope5、CGWindowID 1731 完成独立截图，PNG 370×204，启动对应分享流。 · 原生 capture 09C869B4-2A65-4937-8F40-BF452BD3B235 原尺寸交付。紧凑面板能看到文件名、Where、Cancel 和 Save。


## 定位或复核

先定位内容边界。 在自有 AppKit NSSavePanel 和原 OpenSCAD 面板分别记录紧凑初态。只执行一次原生展开。保持同一窗口代际、位置、前台和已知文件，读取 AX 与 WindowServer 几何，并在短间隔采样同 CGWindowID 的原生 PNG、SDK 单窗口／合成图、独立桌面该区域的裁剪。验收用画面可见的文件名、右侧 Save 和右栏内容，另存源图、交付图 SHA 与 capture ID。若两种原生观测均裁切，记录为面板或系统侧内容；若仅独立窗裁切，用同一个 SCWindow 对比官方 display filter 限定指定 windows。

分离已共享与新采集的状态。 req196 在紧凑大小开始 CG1731 的分享流，req294、349 均记录 sharingStreamReuse=1。产品的一次性截图重新枚举并创建过滤器，分享流本身只维护系统状态指示。并行比较同会话先拍紧凑再展开，与面板已展开后新会话第一次截图。需要保留现行分享和权限行为。只在实机证明流重用影响一次性采集后，才考虑按原精确窗口及已经证实的尺寸变化刷新该流。若 display-filter 有完整像素，可评估限于已证实可见、无遮挡且几何同代的观察备选。无法证明覆盖时保留准确局部语义，避免创建没有视觉依据的全域坐标。


来源 `cua_issues:historical/source-records/replay-200-20261108/D15-042-savepanel-rendered-region.zh-CN.md`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/README-v3.zh-CN.md"]
---

# [Windows] D01-058 · 固定 WindowServer 窗口的 V3 夹具

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

V2 两轮都复现了历史视口、1 点高的开关和 On／默认提供方。V1 的重启提示已消失。V2 的 WindowServer 校验要求同一进程只有一个带标题的可见窗口，但实际设置窗旁各有一个名为 Window、位于 (32,62,66,20) 的独立窗口。两轮停在 baseline_cg，测量操作均未发出。原设置窗的 CG ID 分别为 2498 和 2516，附属小窗为 2513 和 2531。两轮都已清场。V2 两轮报告

V3 在启动时取得唯一的全尺寸窗口，后续按同一新进程、启动时间、CG ID、精确标题 Settings - Security 与原完整窗口几何核对。另一个全尺寸可见窗口会中止测量。已观察到的 66×20 小窗单独归档其标题、ID 和几何；它不参与绑定或输入。其他未知有标题的可见窗口也会中止测量。原有 Chrome 窗口、其他 Chrome 的相同几何冲突，以及原初始前台和完整 AX 视口条件继续独立校验。离线验证

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/README-v3.zh-CN.md`。 内容摘要 `d1d85964a34f8429`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/geometry-layout-v1-implementation.zh-CN.md"]
---

# 单帧几何布局 v1 实现与验收

研发或验收记录。日期 2026-11-25 采用来源标明的日期。

2026-11-25，工作树 ax-rendering-pipeline，基于 a19049da8294 的本地修改。两个版本均使用工作树中已有的 AX 压缩与渲染优化，仅更换本轮布局改动前后的读取引擎。最终 release 的 SHA-256 为 7b0d9fb37fe3a4a0ba4e3cdc451486f861fb10f752d54785f4d51ebe5b52ac9a。算法设计 · 输入输出契约

建立可比较的证据。 从本帧取得原对象、来源次序、结构关系、坐标空间和作用域。矩形经已知变换换到共同空间。窗口、浮层、滚动区界定可比较范围。沿已知裁剪链独立求视口内、部分相交、视口外或未知；祖先有缺框时，另一个必经裁剪区仍可能足以证明元素在外。视口计算

## 验证及边界

布局建树、候选表头与视口分类 · 13 个界面，每个预热后 4 次，逐帧累加三处线程 CPU 时间 · 1.55 ms · 8.03 ms

规范化帧就绪至首份正文，改动前 · 13 个界面，两轮共 104 次，进程 CPU 时间 · 34.84 ms · 100.10 ms

原件涉及 从采集到模型正文、样本和结果、模型能否从首份正文找对编号、耗时与验证边界。

原件 `cua-docs:geo-a11y-compress/geometry-layout-v1-implementation.zh-CN.md`。 内容摘要 `c3d8330954135cd4`。

[同月目录](INDEX.md)

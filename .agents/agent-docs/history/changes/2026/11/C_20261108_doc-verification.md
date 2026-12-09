---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-010-image-coordinate-hints/verification.zh-CN.md"]
---

# D11-010 同一回复中的图像坐标提示候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 a3cf82d87aebefdcbd644eca0bb9a702a7645802 以 301e13d9acc2f8eb12e0e1473118b588bd9c73b6 为基线。独立工作树复现了同一个窗口在两张坐标系不同的图中同时显示默认点位语法。回归使用实际 Save As 的 750×610 独立窗口、1220×748 合成画布、面板偏移 (235,69)，以及两份公开 caption 中重复出现的同窗点位提示。原运行取证 基线红例

候选在实际图像交付确认后，根据既有会话保留的每个窗口图像映射收窄最终提示。图片、窗口身份、捕获 ID、显示像素和原始变换均按原机制保留。其他独立窗口的点位、同一图像等价输出组中的最新有效映射，以及捕获顺序与输出顺序不同时的真实映射仍可使用。最终两种 caption 使用同一筛选结果。工作进程提前结束时，已流出的图片及其事实可以保留，点位语法等待实际交付确认。代码沿用现有返回量预算，最终文本只会收窄。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-010-image-coordinate-hints/verification.zh-CN.md`。 内容摘要 `d54cb7fb95f310fe`。

[同月目录](INDEX.md)

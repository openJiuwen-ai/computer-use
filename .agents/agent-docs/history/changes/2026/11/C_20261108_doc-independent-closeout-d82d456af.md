---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-068/attempt-001/evidence/independent-closeout.zh-CN.md"]
---

# D11-068 独立结果

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

真实 Scribus 1.6.6 运行完成三项业务效果。原始 photo.jpg 的路径、设备号、inode、大小和 SHA-256 在前后独立读回一致。保存后的 SLA 有一个 80×60 mm 图像框，RATIO=1、水平及垂直比例均为 0.25，持久化的是 Free Scaling。图片区域按比例覆盖框架并保留非零偏移。实际控件尝试过 Scale to Frame Size + Proportional，其缩放与偏移不可直接编辑。最终按业务要求验收填满、无拉伸及有效裁切，并记录实际采用的模式。 原始来源与文件摘要 · 实际 SLA · 终态窗口

导出的单页 PDF 由宿主独立渲染。目标框四边内侧和内部的近白像素比例均为零，25 个采样点依据保存比例和偏移映射至原始渐变 JPEG，平均 RGB 通道绝对误差 0.413/255，确认实际打印区域与已保存的局部一致。 PDF 文件 · 实际渲染 · 数值

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-068/attempt-001/evidence/independent-closeout.zh-CN.md`。 内容摘要 `9d40396c0dbc6b90`。

[同月目录](INDEX.md)

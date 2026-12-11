---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D11-010-inkscape-save-as-image-coordinates.zh-CN.md"]
---

# D11-010 Inkscape Save As 的图像坐标与定向点击准备

原始问题快照 `D11-010-inkscape-save-as-image-coordinates.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

DeepAgent 使用 301e13d9 和签名原生驱动 08a0a47ffdbf63ecffadadf990ab491798fcca7eb7b6786fd362b0840a2a6cb1。e15 请求从截图双击 outputs。SDK 成功解析了一个确切窗口和截图绑定，但选中的像素属于同一结果里较晚的合成图，实际命中坐标在文件选择器左栏。原生随后发起了同进程的前台准备，最终拒绝派发。工具调用与原生请求关联 原始 MCP 归档

交付 · 原生截图或画布 · outputs 标签约在 · (272,192) 的解释


来源 `cua_issues:historical/source-records/replay-200-20261108/D11-010-inkscape-save-as-image-coordinates.zh-CN.md`。

[同月目录](INDEX.md)

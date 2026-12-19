---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-011-fixed-root-receiver/inkscape-1.4.4-preconditions.zh-CN.md"]
---

# Inkscape 1.4.4 XML 浮窗和实际缩放判据

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原 e44 的测量按键是普通数字键 3。Inkscape 1.4.4 将 3 绑定到缩放所选内容，将 4 绑定到缩放绘图，将 5 绑定到缩放页面。复验保留 3，并在准备阶段用 5 建立页面基线，再用 Cmd+A 建立确有可见选区的状态。无选区时，按键回执与缩放画面不变可以同时出现。1.4.4 默认键位

在 Worker01 baseline001 的 主窗口截图 中，画布缩放为 84%，状态栏报告已选文字和路径两个对象，工具栏选区尺寸约为 255.265 × 144.155，远小于 800 × 600 的页面。当前画布可用空间足以观察显著放大。只有实际主窗口百分比与截图验证后才记缩放通过。若需要恢复单个画布选区，在最新交付的独立 XML 编辑器截图上单击 行。1.4.4 的树选中回调会选中相应的可绘制对象。该动作无需更改 XML 属性或保存。XML 编辑器选区实现

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-011-fixed-root-receiver/inkscape-1.4.4-preconditions.zh-CN.md`。 内容摘要 `f60b944980a4ce55`。

[同月目录](INDEX.md)

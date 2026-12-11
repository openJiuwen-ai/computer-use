---
topics: ["action-receipts"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-002/evidence/independent-closeout.zh-CN.md"]
---

# D11-012 · Inkscape 圆形剪切与羽化蒙版，受限原任务重放

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01，2026-11-08 14:41:53–14:51:53 UTC，源码 28549a5abefdcbbda8a81f9a4d3451faf61ad9a7、macOS 签名驱动 81a2989efb5ce4e0961b9131fa178e8eacc612b0162106de3a6509a1f9fd2af3。使用 Inkscape 1.4.4，与冻结版本 1.3 有差异，与原素材的生成版本相同。保留原照片对及几何，视图通过应用原生 Zoom Drawing 调整。原位图尺寸 90 × 56.25 mm，完整的 300 px 圆需要扩大位图覆盖。原始输入不预改。

75 个模型公开执行调用与一个退出 reset。到原定 600 秒上限，退出码 130，reset 已确认。三项任务效果均失败。终态中两张照片均保留矩形，XML 中 image1、image2 只有原属性，两者均无 clipPath 或 mask 引用。模型通过 GUI 新建的 circle1 只有 id，没有半径和滤镜。工作目录仅有原只读 SVG，SHA 与初态一致，无保存产物。 画布终态 · 左对象 · 右对象 · 圆节点

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-002/evidence/independent-closeout.zh-CN.md`。 内容摘要 `12417a4d5eed09cc`。

[同月目录](INDEX.md)

---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/worker01-controlled-ab-003-guest/independent-acceptance.zh-CN.md"]
---

# AB003 独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 36c2801f4529e006e03622c50031c7f9dbc3ee3c 可以合入。候选使用真实 Wireshark 和未改写的原生目录，复现了后验目录的 -25202，并保留了正确模态窗口的图像坐标。控制基线收到同形局部缺失后丢失该坐标，透传基线在完整后验目录上仍正常。验收仅涵盖精确当前图像的坐标交付。独立逐帧核对 公开主对照 透传对照

基线 ad07130 · 自动 req21、显式 req40，CG4080 · 原生 req49 完整，relay 只把同轮源 req36 实际报告的 -25202 放入这一帧 · Window 2 图像标为历史，无该窗口点位

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/worker01-controlled-ab-003-guest/independent-acceptance.zh-CN.md`。 内容摘要 `15b8d443c1f19082`。

[同月目录](INDEX.md)

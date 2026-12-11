---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-060/attempt-001/evidence/shotcut-window-field-bounds.zh-CN.md"]
---

# Shotcut 同一搜索框的窗口边界证据与显示候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原任务的自有 Shotcut 26.2.26 PID 31170，CG9758，签名驱动 2168d4a5，SDK 77d7485。原生归档 SHA-256 2c66f6d7acd659990939400eb63713f7592d3e5b3f51c25e3f44ae4e91b113d3。本次用归档的原始帧重放生产解码、语义与渲染，全程在宿主离线完成。 原生归档 · 原始模型日志 · 操作取证

66，行 6773，Filters 打开 · 根 t1 是 AXWindow，(85,68,1270,716)。公开 Element 2 的 t6 是启用的 AXTextField，(-974,-696,240,24)，与窗口无重合。精确反向 AXParent 和已读到的正向 AXChildren 槽均指同一直接关系。AXWindow 属性不支持。 · 2 text field (text-input) (bounds outside observed window) search, Value: ""

## 机制与选择

隔离候选 7838494dfee80d40d90544660953df8682c9ddc7 基于 77d74851538a64936398e2b12c0658b4061f3b2a。仅在 macOS 的紧凑窗口观察中，对同时具有原始窗口直接归属和完整可比较矩形的启用文本框展示一句几何提示。根的全量子树覆盖可缺失，只使用已读到的具体正向子项及完整的反向 Parent。已有 AXWindow 明确指向另一窗口时跳过该提示。独立坐标、未知或退化矩形、边界接触和部分重合均不产生该提示。 采样与比较条件

提示由现有行渲染添加。结构比较只保留派生布尔量，边界关系变化后刷新同一元素行，保持在窗口外的坐标微动无需单独交付。候选不修改原生事实、排序、元素引用、焦点、能力或写入选路。 文字 · 结构比较

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-060/attempt-001/evidence/shotcut-window-field-bounds.zh-CN.md`。 内容摘要 `a2ffe78e59d4d230`。

[同月目录](INDEX.md)

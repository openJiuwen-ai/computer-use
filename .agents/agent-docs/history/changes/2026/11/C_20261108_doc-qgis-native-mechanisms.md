---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/independent-actor-witness/qgis-native-mechanisms.zh-CN.md"]
---

# D16-038 QGIS 原生执行归因

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

e23 CRS 行 · 当前 Element 994 绑定 t1028，原生 Req564 读到 AXRow，当前原生命中 t461 是进度条 AXProgressIndicator，矩形 (452,544,556,24) 覆盖行框 (475,541,383,18) 的中心。Req566 读取该行的两个 AXChildren 槽，位置 0 不可用，位置 1 是 t1034 AXGroup。没有执行请求或派发。 · 该点没有证明命中原行，不能靠忽略稀疏槽位放行。扩大窗口后 t1028 为投影分类，t1029 为 UTM 分类。

e31、e33、e34、e35 弹层 · e31 的 Window11 自动图明确标记历史。e33 在同一次执行中先读图再生成点，点生成在图被交付前以 this UI has no current image mapping 失败，调用结束时才交付 Window11 的可映射截图。e34 改为向 Window11 发键，系统仍报告 Window4 持有键盘输入。e35 向 Window4 发送 Down、Down、Return，菜单值变为 rivers [EPSG:4326]。 · e33 发生在模型交付边界之前，未观察到同一弹层下一次按已交付点执行。e34 和 e35 验证了键盘接收者与弹层观察范围可以分离。

## 机制与选择

本轮 SDK 为 bbc5ba2ee61f516347b1c4dbcd0660eb664c7097，macOS 驱动 SHA-256 为 811ccb52f486253fcf429fd4eef088013032e16a3b19462a0cdc09440a29f98f。以下原生行号均指封存的单一 JSONL 成员 2026-11-08T09-34-23-101Z-7d262f9f-4534-430e-a8e2-8a8df112070e.jsonl。模型端与原生端的代码、标题、执行 ID 和结果状态逐条对应，共 75 次执行，另有一次 reset。

## 验证及边界

e31、e33、e34、e35 弹层 · e31 的 Window11 自动图明确标记历史。e33 在同一次执行中先读图再生成点，点生成在图被交付前以 this UI has no current image mapping 失败，调用结束时才交付 Window11 的可映射截图。e34 改为向 Window11 发键，系统仍报告 Window4 持有键盘输入。e35 向 Window4 发送 Down、Down、Return，菜单值变为 rivers [EPSG:4326]。 · e33 发生在模型交付边界之前，未观察到同一弹层下一次按已交付点执行。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/independent-actor-witness/qgis-native-mechanisms.zh-CN.md`。 内容摘要 `3727db66c11862bd`。

[同月目录](INDEX.md)

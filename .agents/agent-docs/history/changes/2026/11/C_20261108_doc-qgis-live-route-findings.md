---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/qgis-live-route-findings.zh-CN.md"]
---

# D16-038 实机操作路线复盘

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

实际环境为 QGIS 4.2.3，与本任务历史实跑一致。冻结定义写的是 3.34 LTR。运行使用私有 PID 78765／CG 5418、SDK bbc5ba2、原生签名驱动 811ccb52。初态精确原始 GeoJSON 两层，均 EPSG:4326，Processing 可用、输出为空。 就绪回执 · 独立工程检查

第 23 次调用点击 Window 4 的 Element 994。原生解析到同一作用域内可用的 AXRow t1028。直接动作仅有 AXRaise，含义是聚焦。定向鼠标当前命中为 t461，不是行本身。Python 尝试细化控件内部的命中，从该行读取 AXChildren，确认有两个槽，第一个不可用，第二个是不同的 AXGroup t1034，报告 AXPress。没有原生输入派发。应保留这一不派发边界。小尺寸截图只有筛选和最近使用区域，目标 CRS 行不在可见区域；放大后才显示并通过一次实际坐标点击选中。已有证据支持更明确的失败反馈，暂时不能据此确认对可见目标存在 SDK 误拒绝。 精确原生查询

原件涉及 CRS 选择、文件对话框。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/qgis-live-route-findings.zh-CN.md`。 内容摘要 `46ec468a4618732f`。

[同月目录](INDEX.md)

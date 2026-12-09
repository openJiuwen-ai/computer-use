---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-007-clone-source.md"]
---

# TASK-CONTRACT-D11-007-clone-source：参考步骤把克隆源改到目标图

原始问题快照 `TASK-CONTRACT-D11-007-clone-source`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：参考步骤已修正并完成源字段核对；整任务仍为 requires_review，原有合同门槛保留。

源任务 tasks/D11.jsonl 的 setup[2] 与 success_criteria[1] 明确要求从 sample.png 蓝色矩形取样、向 photo.jpg 绘制。reference_steps[0] 却要求在 photo.jpg 中按 Ctrl 取样。GIMP 2.10 的 Ctrl 单击会把所在图像／图层设为克隆源，因此原参考步骤会覆盖原先的 sample.png 源。GIMP 2.10 Clone 官方文档


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-007-clone-source.md`。

[同月目录](INDEX.md)

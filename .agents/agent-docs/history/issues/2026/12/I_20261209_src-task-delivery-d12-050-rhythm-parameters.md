---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-DELIVERY-D12-050-rhythm-parameters.md"]
---

# TASK-DELIVERY-D12-050-rhythm-parameters：固定长度与力度未交付给操作者

原始问题快照 `TASK-DELIVERY-D12-050-rhythm-parameters`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：源合同已修正并完成离线回归；已批准 eligible，实际应用初态与 GUI 复验仍待建立。

原 instruction 要求半拍踩镲、军鼓“调低一些”，没有给两小节长度或精确力度。两小节仅在 input_profile、success／reference 中，军鼓 64、底鼓与踩镲 100 仅在成功条件中。现有 scripts/prepare.py 的 agent/prompt.md 只交付 instruction／scope／materials，因此这些固定目标参数不会随原任务提示交给执行者。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-DELIVERY-D12-050-rhythm-parameters.md`。

[同月目录](INDEX.md)

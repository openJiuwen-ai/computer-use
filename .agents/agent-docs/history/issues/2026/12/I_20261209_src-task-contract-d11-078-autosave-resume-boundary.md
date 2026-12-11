---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-078-autosave-resume-boundary.md"]
---

# TASK-CONTRACT-D11-078：Auto Save恢复要求与补帧初态冲突

原始问题快照 `TASK-CONTRACT-D11-078-autosave-resume-boundary`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：待解决／root合同裁定；priority:null。归属：任务合同/初态与完整目标，不是已确认SDK失败。记录：2026-10-30T09:15:29.063588+00:00。

/instruction：从已保存Blender工程开始渲染动画1–10帧，确认图像序列完整；中断恢复时只补齐缺失帧，保留已完成帧。（原 canonical）。


## 定位或复核

尚未读到本例当前fresh VM dispatch，也未做任何GUI/渲染/恢复。seed矛盾不证明某未来包仍矛盾；若有新包须逐字段核查其依据。本QA未改变原条件、输出、split、source hash或评分，没有宣告模型/SDK失败。

由root明确当前原合同如何处置，或另提版本化一致合同/初态，保留原字段/hash/历史；不能把reference操作写成公共算法规避冲突。实际已存在的输入scene/auto-save/帧1若有，必须有独立来源与初态证据，不能预做待测业务答案。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-078-autosave-resume-boundary.md`。

[同月目录](INDEX.md)

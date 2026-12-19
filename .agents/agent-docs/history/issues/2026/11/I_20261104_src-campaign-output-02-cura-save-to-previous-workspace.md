---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-OUTPUT-02-cura-save-to-previous-workspace.md"]
---

# CAMPAIGN-OUTPUT-02 — Cura保存到上一任务工作目录

原始问题快照 `CAMPAIGN-OUTPUT-02-cura-save-to-previous-workspace`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：模型；归因证据：已确认。

原047/048只选格式，049向现有Save面板发送Return，未切换本任务目录；应用使用上次outputs目录保存。050只是只读检查，原卡提交编号记错。未见SDK将明确新路径改写为旧路径。


## 定位或复核

状态：当前执行者主动报告的模型保存路径误操作；无证据表明SDK错投目标。原输入/保存回执待closed raw完整审阅，任务仍继续正确导出，最终归属/评分由root审。

D15-053/development-83，Cura5.13、68e。原client050选择保存格式后按Return，应用确认将本次切片保存到旧D15-051/development-82/agent/work/outputs/UMS3_mesh.gcode。未看到覆盖确认。当前任务独立workspace合同不允许写旧task，不能以同属测试文件掩盖这次越界。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-OUTPUT-02-cura-save-to-previous-workspace.md`。

[同月目录](INDEX.md)

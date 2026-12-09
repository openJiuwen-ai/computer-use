---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-03-fiji-updater-sequence.md"]
---

# VMRUN-MODEL-03：Fiji首启更新提示选择未独立确认、后续Open被更新器阻断

原始问题快照 `VMRUN-MODEL-03-fiji-updater-sequence`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

更新提示选行后立刻OK无中间观察，后进更新器；更新器存在时Open不出现，取消后Open成功，业务与首启提示需分开。


## 定位或复核

状态：模型/项目/初态混合待归因，保留过程成本。

D16-041：尝试选择Remind me later行后马上OK，两个dispatched回执但后态进入更新器。两输入间无观察，不能分别证明行选择失败还是状态时序。更新器仍存在时首次Cmd+O无文件对话框，取消更新器后观察确认退出，第二次Cmd+O成功。未实际更新应用，不把取消/重发成本从任务pass/fail中删去。原agent/client及evidence/report.md、operations.json保留。真实首启不是已配置理想初态；更新提示选择应与业务Open行为分开审阅。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-03-fiji-updater-sequence.md`。

[同月目录](INDEX.md)

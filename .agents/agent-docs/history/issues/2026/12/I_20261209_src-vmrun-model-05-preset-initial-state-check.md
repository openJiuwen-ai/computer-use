---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-05-preset-initial-state-check.md"]
---

# VMRUN-MODEL-05 Material preset initial-state check omitted

原始问题快照 `VMRUN-MODEL-05-preset-initial-state-check`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：模型/交付执行事实，具体归属由root维护；不是SDK温度编辑失败。

D15-046/development-50的公开dispatch要求先以默认PLA作为合法起点。实际首次向导后材料为GenericABS，执行者未先核对/恢复PLA而修改ABS温度；后来选择GenericPETG并Transfer改动，再保存PETG_custom。最终温度245/240、热床85和材料PETG均由GUI与INI确认，业务任务通过，但原初态没有完全满足。source initial2.7与安装2.9.6差异、默认选择、模型未核初态与原生AX错误分别记录，不能全部归SDK。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-05-preset-initial-state-check.md`。

[同月目录](INDEX.md)

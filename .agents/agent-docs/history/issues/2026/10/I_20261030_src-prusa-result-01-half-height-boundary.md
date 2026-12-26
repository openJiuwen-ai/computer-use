---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-RESULT-01-half-height-boundary.md"]
---

# PRUSA-RESULT-01：D15-050模型多色分界超过半高

原始问题快照 `PRUSA-RESULT-01-half-height-boundary`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

2026-10-30。状态：已确认，待补跑验证。归属：模型区域选择与效果验证问题。关联development-81 / D15-050 / PrusaSlicer2.9.6 / driver68e。

公开dispatch要求40mm闭合长方体上半部挤出机2、下半部挤出机1。原G-code经G21/G90/M83、tool/XYZ/E及printing-object/role解析，模型T0层0.2..21.2共106层，T1层21.4..40共94层。Z20.2..21.2六层均有T0实体External perimeter正挤出；原半高要求已可证不满足。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-RESULT-01-half-height-boundary.md`。

[同月目录](INDEX.md)

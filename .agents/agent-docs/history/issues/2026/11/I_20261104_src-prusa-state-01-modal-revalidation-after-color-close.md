---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-STATE-01-modal-revalidation-after-color-close.md"]
---

# PRUSA-STATE-01 — 颜色面板关闭后App坐标被旧modal复核挡住

原始问题快照 `PRUSA-STATE-01-modal-revalidation-after-color-close`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

旧颜色panel关闭后的modal复核与Wizard029 begin拒绝分列；当前Wizard初始化完成后原App已真派发但不导航，已由283独立追踪，不能当旧modal原因。


## 定位或复核

状态：待归因；与ParaView IMG-WINDOW-01字面拒绝相近，仅作线索，不宣称同根因。

D15-050/development-81，PrusaSlicer2.9.6、70ad/68e。051有terminal且红色FF0000已确认；052普通关闭颜色面板。053对槽2App坐标点击返回begin/native previously observed modal surface cannot be revalidated、effectnone；055/073也有该字面拒绝，029为更早配置向导阶段的相邻拒绝，是否同生命周期须另核。原actor随后fresh观察并使用exclusive桌面坐标完成后续配置，不能把补救当App原首效。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-STATE-01-modal-revalidation-after-color-close.md`。

[同月目录](INDEX.md)

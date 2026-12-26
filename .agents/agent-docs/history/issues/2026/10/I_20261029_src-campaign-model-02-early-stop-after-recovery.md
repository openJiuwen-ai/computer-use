---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-02-early-stop-after-recovery.md"]
---

# CAMPAIGN-MODEL-02：发现故障并恢复后提前结束完整任务

原始问题快照 `CAMPAIGN-MODEL-02-early-stop-after-recovery`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：已修正调度指导，后续执行效果待验证；D11-018 业务仍未完成，需续行。

归属：协调／调度提示问题，不能直接当作 SDK 阻塞，也不只归责执行者。


## 定位或复核

runs/2026-10-30-macos-vm-openscad-replacement-diagnostic-01 在可交付Open File图像的情况下，App树/目录不可用后未尝试Computer桌面观察与视觉输入，011因已知modal无法重验证而停止，随后reset/close。原900秒尚未耗尽、W/H均0。这个停止是否过早及派发说明是否过窄需要结合安全目标证据判断；不能把App范围拒绝或树不可用直接写成所有合法路线均不能完成，也不据此自动归责模型。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-02-early-stop-after-recovery.md`。

[同月目录](INDEX.md)

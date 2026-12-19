---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/RESEARCH-AX-02-local-confirmation-deadline.md"]
---

# RESEARCH-AX-02：局部效果确认可能越过自己的采样期限

原始问题快照 `RESEARCH-AX-02-local-confirmation-deadline`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并通过机制回归及最终集成验证。归属：点击效果确认 Pass。日期：2026-10-29。

ConfirmNativeToggleEffectPass 设定 0.5 秒局部确认窗口，但原实现只在循环末尾检查期限。首读、稳定等待或最终回读超过该期限时，仍可能从 stable 分支直接返回已确认。


来源 `cua_issues:historical/source-records/cua-dataset/RESEARCH-AX-02-local-confirmation-deadline.md`。

[同月目录](INDEX.md)

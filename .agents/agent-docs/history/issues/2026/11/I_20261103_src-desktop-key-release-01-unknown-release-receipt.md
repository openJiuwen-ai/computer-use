---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/DESKTOP-KEY-RELEASE-01-unknown-release-receipt.md"]
---

# DESKTOP-KEY-RELEASE-01：unknownRelease 模型的过期完成期望

原始问题快照 `DESKTOP-KEY-RELEASE-01-unknown-release-receipt`。日期 2026-11-03 采用来源标明的日期。

## 来源所载现象

状态：已修正夹具，相关自动化验证通过；priority: null。生产 SDK 未修改，未据此声称发现或修复真实 GUI 故障。

2026-11-03 归因：2e955c0e7dfe9456f1b4a8bc7b77a5af679fbd20 已使 PairedInput.run 在最终 release 未确认时拒绝原语完成；旧 NativeDesktopKeyQueryBudgetTests 仍将“四次 post 调用返回”归为成功，并期望第四次成功后的维护查询。


来源 `cua_issues:historical/source-records/cua-dataset/DESKTOP-KEY-RELEASE-01-unknown-release-receipt.md`。

[同月目录](INDEX.md)

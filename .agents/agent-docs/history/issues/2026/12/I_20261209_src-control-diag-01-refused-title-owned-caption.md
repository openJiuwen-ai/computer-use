---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-CONTROL-DIAG-01-refused-title-owned-caption.md"]
---

# [macOS] MACOS-CONTROL-DIAG-01：标题拒绝缺少当次原控件的标签归属证据

原始问题快照 `MACOS-CONTROL-DIAG-01-refused-title-owned-caption`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决并随正式d37ec970合入，范围为默认off原控件失败取证缺口；8e实际失败分支仍stale/0payload，不能改写成输入成功。后续d37独立修复Source标题连续性并通过原API首效/全门；诊断与输入两scope分列。Root精确FF并复用同一签名App，无重测/重建/GUI。

来源为 development VMRUN-STATE-01 2026-11-04 当前4d新 owned 复现。PURE身份日志已明确原AXButton的Title由Source变空；旧token随strict refusal退休，此后public read交出新按钮，其文本后代标签不能倒填原对象。现有原始日志不足以区分旧按钮仍承载原caption和旧按钮已变空壳/标签重新归属；这是一项独立诊断缺口，不是已证输入守卫错误。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-CONTROL-DIAG-01-refused-title-owned-caption.md`。

[同月目录](INDEX.md)

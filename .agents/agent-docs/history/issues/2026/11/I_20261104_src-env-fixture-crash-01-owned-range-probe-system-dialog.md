---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/ENV-FIXTURE-CRASH-01-owned-range-probe-system-dialog.md"]
---

# ENV-FIXTURE-CRASH-01：旧测试夹具崩溃提示遮挡验收初态

原始问题快照 `ENV-FIXTURE-CRASH-01-owned-range-probe-system-dialog`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：环境前置；归因证据：已确认。

自有旧fixture崩溃提示在任何SDK input前已遮挡初态，当轮write/input均零；属于测试环境残留，Ignore后继续不证明新驱动导致崩溃。


## 定位或复核

状态：崩溃原因待归因；当前提示已在 E2 通过一次 Ignore 关闭，后续验收已继续。

E 初始 Desktop 画面出现系统提示“ReplacementRangeLossProbeV2 quit unexpectedly”，遮挡 Audacity Export。演员在任何输入前停止；原始记录 native_write_begin/execute/input_activity 均为0，随后正常 close/reset/终态释放。因此该轮为环境初态阻挡，没有 Element 输入或后置诊断样本。


来源 `cua_issues:historical/source-records/cua-dataset/ENV-FIXTURE-CRASH-01-owned-range-probe-system-dialog.md`。

[同月目录](INDEX.md)

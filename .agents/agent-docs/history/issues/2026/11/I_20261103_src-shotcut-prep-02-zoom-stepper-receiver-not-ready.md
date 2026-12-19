---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/SHOTCUT-PREP-02-zoom-stepper-receiver-not-ready.md"]
---

# SHOTCUT-PREP-02：Zoom stepper 替换在准备阶段受阻

原始问题快照 `SHOTCUT-PREP-02-zoom-stepper-receiver-not-ready`。日期 2026-11-03 采用来源标明的日期。

## 来源所载现象

状态：允许遗留第 1 类，当前原元素替换仍未支持。仅限 Shotcut 26.2.26 此 SPR 状态：应用未提供可确认的 AX 文本接收者及全文替换信息。旧68e54实际根因独立未知，priority=null。

D12-058的015公开树给出1493 stepper（text-input、replace unknown、Value 1000）。016先对时间字段1389替换并按Return，两项已派发；随后对1493请求 typeText('50', replace=True) 报native receiver context is not ready，并说明本项请求输入未发送。后续x/y及尾随read均没有执行，不能把整个批次记为零输入。


来源 `cua_issues:historical/source-records/cua-dataset/SHOTCUT-PREP-02-zoom-stepper-receiver-not-ready.md`。

[同月目录](INDEX.md)

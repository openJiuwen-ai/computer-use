---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALENDAR-OBSERVE-01-date-children-unavailable.md"]
---

# CALENDAR-OBSERVE-01 — 隐藏日历后日期子项不可读

原始问题快照 `CALENDAR-OBSERVE-01-date-children-unavailable`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或系统；归因证据：已确认。

原两次AXChildren在原生Count及single getter即-25200；公共链忠实保留error/unknown，恢复日历后同token返回三子项。可定位为该状态下AX关系服务异常，不是成功子项被展示丢弃。


## 定位或复核

状态：本轮已沿原生→公共链有限定位，未证SDK丢失成功payload；原AX系统/provider具体原因仍待归因，未按修复关闭。

D04-014/development85/68e，020取消D04-B勾选后021日期list children返回-25200不可用，实际PNG明确A可见/B消失；022勾选B后新树重新出现D04-B Test。视觉与后续树足以业务验收，当前不能把provider错误当作模型未隐藏/SDK错写，也不因为业务pass关闭观察问题。原client mcp-a41e4a21c263-020/021/022、PNG与closed raw SHA9546b0539f40955a9ad14c549ee4ed440a0afbc4df6895e0c05ad92d8d137e41保留。


来源 `cua_issues:historical/source-records/cua-dataset/CALENDAR-OBSERVE-01-date-children-unavailable.md`。

[同月目录](INDEX.md)

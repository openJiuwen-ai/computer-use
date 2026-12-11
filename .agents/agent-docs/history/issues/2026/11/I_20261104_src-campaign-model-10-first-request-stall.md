---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-10-first-request-stall.md"]
---

# CAMPAIGN-MODEL-10：已准备执行者长期未发首请求

原始问题快照 `CAMPAIGN-MODEL-10-first-request-stall`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：执行编排与服务；归因证据：已确认。

领取后无host bridge/guest SDK/请求文件或输入，运行标志停留；责任边界在操作者启动/服务调度，非SDK调用耗时。安全中断交接后新执行者16.585秒发首请求。


## 定位或复核

状态：调度已调整并验证接续恢复，执行者停滞的底层原因待归因。归属：模型执行／编排，非SDK耗时。

PRUSA-DESKTOP-KEY-BUDGET-01于04:36:10.746906Z领取，04:39:25实测host bridge、guest SDK及请求文件均为0，Agent却仍显示running。Root中断并核实interrupted及无在途后，同一时钟／attempt0交给另一已准备Terra；新执行者在交接后16.585秒发出首请求，但已接近300秒阶段截止，原场景未建立而core0收尾。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-10-first-request-stall.md`。

[同月目录](INDEX.md)

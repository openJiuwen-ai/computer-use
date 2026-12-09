---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-03-open-panel-horizontal-scroll.md"]
---

# MEDIA-WRITE-03: Open panel offscreen item click stalls during scrolling

原始问题快照 `MEDIA-WRITE-03-open-panel-horizontal-scroll`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

旧横滚bar0→1已暴露目标但准备报告无进展；当前独立慢读回、service wheel/click三个机制已各修且完整Element链绿。


## 定位或复核

从本卡定位并复现了独立一般机制 MACOS-CLICK-EXPOSURE-01：真实滚动已暴露目标，但返回可见 frame 的慢查询耗尽 0.4s 局部等待，原实现仍要求额外 60ms 稳定而误报无进展。旧源码故障回归及真实 AppKit 原 Element.click 负例均成立；候选同初态一次调用完成一轮滚动及一次点击，已合入 6728bd23，相关边界回归通过。

本历史 trace 没有每次 viewport 读回时序，不能据新夹具补写原根因；历史归因保持 pending。该次单机制验收时，独立 Shotcut 后台文件选择器的一次元素点击仍无进展，后图水平条保持 0／目标未显示，与历史“条变 1、目标已显示”的状态不同，没有触发新增的完成条件；单列为失败，不冒充本卡整项已解决，也未证为新回归。原件及明确范围见上述新卡和短记录。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-03-open-panel-horizontal-scroll.md`。

[同月目录](INDEX.md)

---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/INTERACTION-CAPABILITY-01-modifier-click.md"]
---

# INTERACTION-CAPABILITY-01：公开修饰键点击表达能力

原始问题快照 `INTERACTION-CAPABILITY-01-modifier-click`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：项目接口；归因证据：已确认。

公开ClickOption只有button/count，不能原子表达Shift+click且pressKey不保留跨调用modifier生命周期；是明确能力缺口/需求候选，非已证既有click实现漏发Shift。


## 定位或复核

状态：能力需求候选，待评估；未改API/实现，不是已确认执行缺陷。

D11-012规划时核对src/types.py ClickOption和src/client/parameters.py click：仅button/count，没有modifier；pressKey是完整chord，也没有可跨调用保留ShiftDown的公开生命周期。对需要Shift+click对象增选的任务，目前不能围绕目标表达此意图。不能用不支持的pressKey("shift")或私有注入拼接补足。


来源 `cua_issues:historical/source-records/cua-dataset/INTERACTION-CAPABILITY-01-modifier-click.md`。

[同月目录](INDEX.md)

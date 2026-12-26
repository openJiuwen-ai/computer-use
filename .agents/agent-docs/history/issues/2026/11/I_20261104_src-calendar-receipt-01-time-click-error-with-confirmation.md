---
topics: ["action-receipts"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALENDAR-RECEIPT-01-time-click-error-with-confirmation.md"]
---

# CALENDAR-RECEIPT-01 — 时间按钮AX错误与series确认并存

原始问题快照 `CALENDAR-RECEIPT-01-time-click-error-with-confirmation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

title输入已发送，后续time按钮AX调用-25204/effectpossible；OnlyThisEvent可能由标题失焦提交产生，不能据随后弹窗判time点击成功。


## 定位或复核

状态：待归因，不把前段title成功与后段time click合为成功。

D04-012/development91，017同请求先原164.typeText Special明确dispatched，再原1071时间button.click返回AX-25204/effectpossible，后续app.read未运行。018独立观察出现OnlyThisEvent确认且新标题可见；019选择OnlyThisEvent，后续正常编辑时间。没有重放017不确定click；title替换和time click各自保留真实进度，确认popup可能由失焦提交标题引起，不能直接当time click本身成功或provider忽略。


来源 `cua_issues:historical/source-records/cua-dataset/CALENDAR-RECEIPT-01-time-click-error-with-confirmation.md`。

[同月目录](INDEX.md)

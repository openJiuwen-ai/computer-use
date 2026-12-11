---
topics: ["action-receipts"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-RECEIPT-01-error-with-positive-ui-effect.md"]
---

# PRUSA-RECEIPT-01 Native error receipts with later positive UI effect

原始问题快照 `PRUSA-RECEIPT-01-error-with-positive-ui-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

多App AX-25204与后续菜单/对话框并存，原回执保留possible正确；110004 New没有唯一正向效果，各案不能统一标成功或统一提供方同根。


## 定位或复核

状态：事实待归因；不把possible自动判操作失败，未声明SDK修复。

D15-046/development-50，PrusaSlicer2.9.6，GPT-6.1Terra，worker01/185d/exclusive。启动read002超时后003–006观察正常窗口；011向导Next AX-25204/possible，013观察已进入更新；024编辑预设按钮AX-25204/possible，026已有菜单；035保存预设按钮AX-25204/possible，038出现保存对话框。每项执行者先观察，无输入重放；后状态若可唯一归原调用，应把reviewed effect确认为成功，而保留original receipt的不确定。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-RECEIPT-01-error-with-positive-ui-effect.md`。

[同月目录](INDEX.md)

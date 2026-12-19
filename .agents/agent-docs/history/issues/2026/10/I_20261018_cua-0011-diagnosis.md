---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261018_cua-0011"]
sources: ["cua_issues:windows/issues/CUA-0011/diagnosis.md"]
---

# [Windows] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树 · 定位

CUA-0011 的定位。编目日期 2026-10-18 采用来源标明的日期。

2026-10-18，Asia/Shanghai，优化端诊断。

正式 Codex C4 实机先观察到 Outlook 两次、腾讯会议一次整树失败；均保留窗口图片。没有重放此前输入来掩盖失败。

独立原生客户端只修改自身 IUIAutomation2 实例的 TransactionTimeout：350、300、200、100、50 ms 均可读回；20、10、5、2、1 ms 均返回 ArgumentException / 0x80070057。退出恢复自身原值 20000 ms。未改系统超时或电源策略。

来源 `cua_issues:windows/issues/CUA-0011/diagnosis.md`。

[原记录 · \[Windows\] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树](I_20261018_cua-0011.md) · [同月目录](INDEX.md)

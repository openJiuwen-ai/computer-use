---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261018_cua-0011"]
sources: ["cua_issues:windows/issues/CUA-0011/comparison.md"]
---

# [Windows] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树 · 对照

CUA-0011 的对照。编目日期 2026-10-18 采用来源登记日期。

本项由优化端实机回归中发现，尚未取得 Codex Computer Use 的同场景独立比较，不标为通过。本项目 C4/C5 的机制对照及自测不能替代它。测试端接手后需固定两个入口版本并串行对照；内部 TransactionTimeout 参数没有等价公开接口时，分别说明机制检查与真实应用读取对照的范围。摄像头告警缺少确定触发条件，不通过破坏设备状态或制造占用来伪造复现。

来源 `cua_issues:windows/issues/CUA-0011/comparison.md`。

[原记录 · \[Windows\] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树](I_20261018_cua-0011.md) · [同月目录](INDEX.md)

---
topics: ["foreground", "window-observation", "performance"]
relations:
  follows: ["I_20261017_cua-0008"]
sources: ["cua_issues:windows/issues/CUA-0008/optimizer-comparison.md"]
---

# [Windows] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树 · 后续记录

CUA-0008 的后续记录。编目日期 2026-10-18 采用来源登记日期。

原始前台拒绝条件自然再次出现，没有强行激活系统隐藏窗口制造条件。观察到 HWND=131840 / PID=8368 / TID=19180 / GameInputServiceWindow，不可见；三轮前后不变。120 行、两列的同一原生 ListView，顶部 ROW_001、无选中，guard=KEEP_UNCHANGED。

旧正式聊天 MCP 9133f9270670：同现场同一窗口 App.read 返回 Tree: unavailable，隔离 UIA provider 超过 5000ms；截图仍保留。没有重新输入或选择列表。

候选 02：每轮 reset 后经非 editable wheel 的标准 MCP 客户端重新发现同一窗口，三轮原生内容 inspect 分别 4078、4063、4078ms，返回 28、31、30 个节点，均保留超时字段、未读关系、总行数和前台准备不可用的说明。整次 App.read 约 5.20、5.19、5.19 秒，含另外的截图命令，不能把它与单条原生 5000ms 硬上限直接相比。每轮独立状态均无选中、guard 不变。

来源 `cua_issues:windows/issues/CUA-0008/optimizer-comparison.md`。

[原记录 · \[Windows\] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树](I_20261017_cua-0008.md) · [同月目录](INDEX.md)

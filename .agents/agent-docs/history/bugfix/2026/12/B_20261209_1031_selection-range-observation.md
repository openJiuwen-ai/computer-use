---
topics: [window-observation, action-receipts]
relations:
  fixes: [I_20261208_0125_date-fields-collapse]
sources: ["!81", "2fab78d39196602490a981f67fdfa30dbb408c39", "cua_issues:issues/CUA-0415/issue.md"]
---

# [macOS] 收窄观察中的选区查询，保留已展开的日期字段

独立监测看到了日期字段在点击后出现。随后，读取未聚焦静态文本的 `AXSelectedTextRange` 会使字段收起。普通 AX 树采集和自动写后回读都可能触发该查询。12 月 9 日 10:31 的实现提交同时调整了两处观察入口，保留显式精确查询和真实文本输入的选区能力。[实现提交中的原生读取](https://gitcode.com/xutuo/computer-use/blob/2fab78d39196602490a981f67fdfa30dbb408c39/os_adapter/macos/Sources/Read/AXAttributeReader.swift) · [写后观察](https://gitcode.com/xutuo/computer-use/blob/2fab78d39196602490a981f67fdfa30dbb408c39/computer_use_engine/interaction/write/request/observation.py)

在原日程上，三轮普通定向点击和一轮显式 AXPress 均一次打开并保留日期字段。一轮普通点击期间，另一进程保持前台。原生回归分别覆盖批量采集未聚焦静态文本、显式查询以及仍有选区的输入控件。这些结论对应实现提交和本次实机复验。[原生回归](https://gitcode.com/xutuo/computer-use/blob/2fab78d39196602490a981f67fdfa30dbb408c39/os_adapter/macos/Tests/AXStaticTextRangeTests.swift) · [实现 PR](https://gitcode.com/openJiuwen/computer-use/pull/81)

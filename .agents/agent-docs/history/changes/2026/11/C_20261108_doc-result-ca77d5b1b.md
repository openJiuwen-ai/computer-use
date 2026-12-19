---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/firefox-receiver-focus-dedup-live/live-worker01-001/RESULT.zh-CN.md"]
---

# Firefox 地址栏重复聚焦 A/B 第一次实机结果

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

结果是 候选实机对照未到测量阶段。两臂同一 Firefox 159.0.1 私有进程 PID 59456、窗口 CG 10656、出生戳与 1280×738 几何，分别使用确切签名基线 0d3b6d6／2168d4a5… 和候选 d4da6cf／0a82abe2…。两臂都通过实际会话准入，原生 hello 与连接策略禁用全局输入。 核验与哈希 · 窗口身份

基线延迟正例成立。设置搜索框 t232 AXTextField 报告有焦点，地址 t31 AXComboBox 仍为 false。req115 实际调用一次 AXFocused=true，返回状态 0 但准备未确认。req116 重新确认同一个地址接收者后，req119 才定向完成一次替换，独立 req140 回读 about:preferences#downloads。原生发送了两个已配对键事件至 PID 59456／CG 10656。 写回包 · 独立回读

原件涉及 下一次实机设计。

原件 `cua-docs:evidence/replay-200-20261108/catalog/firefox-receiver-focus-dedup-live/live-worker01-001/RESULT.zh-CN.md`。 内容摘要 `7c78c0fe52acb46a`。

[同月目录](INDEX.md)

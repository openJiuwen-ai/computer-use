---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-041/attempt-002/evidence/firefox-url-text-cross-case.zh-CN.md"]
---

# D01-041 Firefox 地址栏文本路线对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

只核对模型第 17–20 次调用，对应原生 MCP execution 16–19。源码 0d3b6d6、同签名驱动 2168d4a5、Firefox PID 55195／CG 10511／原 root 0，全局输入禁用。 运行锁定与日志哈希 · 模型 journal · 原生日志

e17，窗口级 Cmd+T → Cmd+L → App.type_text(window=0) · req299/321 定向键已到同一进程／CG。新标签和地址建议确实出现。req327 同时看到地址 t31 AXExpanded=true、AXFocused=false，应用读种子仍指原 article.txt 的 AXWebArea t6。req342 对窗口插入只返回 key_sequence supported=no 和明确的 local-Web Unicode 隔离拒绝。该插入没有 execute、没有 AXFocused 操作，后续 Return 没开始。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-041/attempt-002/evidence/firefox-url-text-cross-case.zh-CN.md`。 内容摘要 `8bab20f0ffcdb36a`。

[同月目录](INDEX.md)

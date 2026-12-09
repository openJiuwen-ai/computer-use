---
topics: ["window-observation", "agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/worker02-pair-003/RESULT.zh-CN.md"]
---

# Worker02 真实 Firefox 数值 AXValue 对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Firefox 159.0.1 的 HTTP 代理端口在两组中均以未提交草稿 12 开始。HTTP、HTTPS、SOCKS 地址均为空，HTTPS 和 SOCKS 端口为 0，HTTP 原控件拥有焦点。测试使用同一私有 profile 的新浏览器进程和各自精确窗口，每组只测一次 Element.type_text("345", replace=True)。

基线 · 6a3bebe／5fa79e15…，Firefox PID 31246／CG 2512 · input_unavailable，effect none，零请求输入 · HTTP 端口和 AX 显示叶仍为 12，画面也是 12

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/worker02-pair-003/RESULT.zh-CN.md`。 内容摘要 `b4886fd3655d4d82`。

[同月目录](INDEX.md)

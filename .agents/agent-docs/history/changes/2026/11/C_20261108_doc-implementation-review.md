---
topics: ["foreground", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d16-001-related-focus-live/implementation-review.zh-CN.md"]
---

# D16-001 写后 AX 焦点摘要

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

最终候选 79450b0daa4491d80711526297f295cc7da9a00a 包含 74fdc8ef58dceb552cec89120889ebf36738f12c 的实现和一个仅修改测试替身的提交，基线为 6a3bebe9d6198983e616dbf42e24595c82065f36。原生目录树均为 7f330cd947c67e47fcc926c65f14be2a8acc01f6。可复用签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。

原生 e29 req329 报告窗口 0 为应用内焦点窗。随后的 req332 针对同会话、scope0、根 t1，返回正向的 toolkit.focused_read_seed，其属性为应用 AXFocusedUIElement，状态 confirmed，指向同窗编辑器 t560；同时编辑器自己的 AXFocused=true，Console t39 为 false。原始公开 e29 是 diff，未含未变的 #585 焦点行。e33 req405 反向确认为同一窗口中的 Console t39／#192。 原始诊断 公开执行档案

原件涉及 签名实机对照。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d16-001-related-focus-live/implementation-review.zh-CN.md`。 内容摘要 `66de677db06be093`。

[同月目录](INDEX.md)

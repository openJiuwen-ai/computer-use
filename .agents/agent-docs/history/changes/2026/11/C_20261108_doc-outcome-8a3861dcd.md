---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d15-061-write-begin-live/live-worker01-001/outcome.zh-CN.md"]
---

# Worker01 真实签名写入 admission 对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本次比较在同一个 Worker01 桌面完成。基线 SDK 为 77d7485，候选为 3f09733，macOS 驱动与 AppKit 夹具各自两侧字节一致。两臂分别通过真实 MCP 交付精确自有窗口，再运行一次明确窗口的 App.press_key('t', window=n)。均禁用全局输入。

基线 · 私有 PID32754 / CG9820，req40 成功 begin 由原生 stderr 和匹配的原生回复交叉确认，代理只扣留该回包。29,995 ms 时取消相同 req40，再等 750 ms 后退役 · execution_unknown / Effect: possible · 零 execute，零 native input activity，夹具、剪贴板、鼠标和桌面不变，原会话退役，驱动与两个共享流停止，reset ACK

原件 `cua-docs:evidence/replay-200-20261108/catalog/d15-061-write-begin-live/live-worker01-001/outcome.zh-CN.md`。 内容摘要 `56020cfd572a2b25`。

[同月目录](INDEX.md)

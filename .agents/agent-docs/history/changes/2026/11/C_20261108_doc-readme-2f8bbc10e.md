---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/README.zh-CN.md"]
---

# R200-P002 实机对照夹具

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

通过生产 MCP 和未修改的签名 macOS 原生驱动，对自有 AppKit 窗口执行一次 App.click(at=p, window=ref)。独立进程代理只丢弃与该点击对应的 finish 成功回包。驱动仍实际收到并完成 finish。MCP 走自己的超时、取消和会话退役路径。夹具禁止全局输入、重复写入和写往其他捕获目标。

在宿主可先校验或重建夹具。压缩包已在 macOS 宿主编译、ad hoc 签名并通过 codesign 验证，构建过程未启动应用。

原件 `cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/README.zh-CN.md`。 内容摘要 `873281f7ee385e27`。

[同月目录](INDEX.md)

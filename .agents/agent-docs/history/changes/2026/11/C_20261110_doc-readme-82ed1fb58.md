---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-transport-lifecycle-20261110/README.zh-CN.md"]
---

# Rust 驱动会话关闭等价验证

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

以冻结 SDK 源码树 670551a2f8d2799bdefa641d114563fd3ac493c3 为基线。此处的候选为专项验证树，驱动、MCP 和 Agent 与冻结基线相同。测试使用自有协议 6 子进程，未操作桌面。

失败回包先清空公开会话和待完成请求，再执行连接错误诊断。诊断处理器可以重入关闭；第二次关闭不再重复发布待完成请求的终态，也不覆盖首个错误。旧候选在此处暴露了旧会话和两个终态。

原件 `cua-docs:evidence/sdk-rust-transport-lifecycle-20261110/README.zh-CN.md`。 内容摘要 `f40eadc629ed413c`。

[同月目录](INDEX.md)

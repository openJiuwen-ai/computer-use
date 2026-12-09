---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:evidence/ax-rendering-pipeline-20261116/native-agent-validation.zh-CN.md"]
---

# [macOS] 渲染改造的 macOS 原生与 Agent 验证

研发或验收记录。日期 2026-11-16 采用来源标明的日期。

2026-11-16。在专用分支 codex/ax-rendering-pipeline 使用同源构建的 macOS 驱动。驱动 SHA-256 为 3c73080563cf276dc15d080e3b15c4ce3380ac81582739c542513b72b64353b2。原 develop 工作树由其他工作继续使用。

SDK 实机验收使用仓库里的临时 AppKit 编辑器。已通过应用目录确认窗口、读取文字、用展示编号 1 定位元素、直接读取该元素的观察和文本、替换文本并读回。初始观察的 read_details(element=1) 仍返回初始文本。此轮加载的 Rust 扩展为 87083ecf73eb0519148b80e8bb11c70bd297dbd4aeecb73b5fdbd57bc502e6ed。

原件 `cua-docs:evidence/ax-rendering-pipeline-20261116/native-agent-validation.zh-CN.md`。 内容摘要 `e38561433530a74e`。

[同月目录](INDEX.md)

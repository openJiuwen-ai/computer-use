---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/ax-rendering-pipeline-20261116/linux-logical-record-diff.zh-CN.md"]
---

# GTK 文件选择器局部差分

研发或验收记录。日期 2026-11-16 采用来源文件或批次日期。

以 Linux 候选包实际交付的两次 GTK 文件选择器读取为输入。两份 AT-SPI 捕获的 389 个原生身份完全相同，第二次读取补齐了四个原有占位节点的实际属性。原生会话的 MCP 结果第一次为 26,115 字符，第二次差分为 49,988 字符，差分标出了 155 个修改和四个新增观察。

原始响应保存在本地私有重放包 ~/.computer-use/replay/ax-rendering-linux-native-20261116.tar.gz。两份响应的 ID 为 8 和 17。在同一台 Mac 上将两份响应送入候选核心，使用相同稳定编号和 SDK 交付路径，修改前复现了相同的 155 个修改和四个新增观察。重放省略实时窗口等上下文，因此字符数与原生 MCP 实录略有不同。

原件 `cua-docs:evidence/ax-rendering-pipeline-20261116/linux-logical-record-diff.zh-CN.md`。 内容摘要 `6323ae8df74d82f6`。

[同月目录](INDEX.md)

---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/api/decisions.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# Python Decisions 接口

设计或调查。日期 2026-10-30 采用Git 提交日期。

宿主配置一次，Agent 只传一个目标。原生 Decisions 与 Chat 本地适配器走同一个执行循环：

需要文字时，给出明确的原文，例如 await app.execute('导出当前文档，文件名为 "report.txt"')；长文本或含引号的内容可用 await app.execute("将标题替换为提供的文字", {"texts": [title]})。第一阶段从这些原文中选择输入，不让 Decisions 生成任意文字。支持直双引号、中文双引号、「」 与反引号；绝对路径还提供原样的文件名和父目录供选择，不自行扩展路径或猜测文件名。

原件 `cua-programmatic-toolkit:docs/api/decisions.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `7fcabbf1299afce4`。

[同月目录](INDEX.md)

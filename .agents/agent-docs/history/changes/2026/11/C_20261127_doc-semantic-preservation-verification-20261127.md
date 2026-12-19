---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/semantic-preservation-verification-20261127.zh-CN.md"]
---

# 已采集无障碍信息的语义保持验证

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

同一窗口内只有一个 11 号按钮 Unique command。在它外面插入不同层数的匿名 AXGroup，每层动作目录完整且为空，无独立状态和标签，矩形相同，按钮原编号固定。此次调用栈下得到以下首次 MCP 输出。

0、2、10、40、80、120、180 · 均为完全相同的 2 行 · 41

## 验证及边界

记录包含输入构造规则、每份归档的哈希、汇总、MCP 原文和有界穷举的结果。脚本作为文档附件，以文本形式保存。运行目录为 ax-rendering-pipeline 工作树，使用该树的 .venv、现有归档及 Rust 工具链；没有新采集、桌面输入或项目代码改动。逐项证据 JSON · 可复算的验证过程

本次实际加载 CPython 3.11.16、原生契约 5，扩展 SHA-256 为 eb86b71720ab3c8afbb1cc57d43686fe9880a9189e873a559e334108a58c692d。检查前后，工作树相对 HEAD 的既有二进制 diff 摘要一致（5a6f7f16ee4df7706a9ebc632d137521726812891b5d19b05a7bd8898e02e3cb），非忽略未跟踪文件的路径及内容清单摘要一致（83351d84fc175c03c474cd787bd6608221ab9021352863a88149d3e4efde8e…

原件涉及 验证对象与判定方法、可以由现有代码推出的局部性质、已确认的问题、F1 菜单按钮明确报告已收起，正文与未知相同、F2 名称文本可以与真实动作或值产生完全相同的正文、F3 同一基线可以产生相同 diff，而当前完整观察给出不同选区。

原件 `cua-docs:geo-a11y-compress/semantic-preservation-verification-20261127.zh-CN.md`。 内容摘要 `6959644e74d5a623`。

[同月目录](INDEX.md)

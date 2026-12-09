---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-072/attempt-001/evidence/scribus-font-size-route-audit.zh-CN.md"]
---

# D11-072 Scribus 正文字号与提交

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮为 Scribus 1.6.6、SDK bf45f84e1e98543d45b9d3586c58be1105434097、签名驱动 SHA-256 98b39ca7a0ca187accbfa7ffc7e4f5fb51acc52dfa5d75ba0b9727939be1e87a。以下 e 编号为公开工具调用，原生请求号及解压行号均对应同一次运行。 模型原始记录 · 原生日志 · 实际版本与初态

操作员准备 · Story Editor 窗口内，对正文 Element 135 全选，精确字号 Element 107 执行 type_text('14', replace=True) 和定向 Return，读回 14。经 Story Editor 的定向 Cmd+W 应用至文本框。初态 SLA 同一文本框的 20 个正文 ITEXT 记录均显式为 14 pt，文档 DSIZE 为 12，文本框 DefaultStyle 为空。 设置 · 应用 · 初态 SLA

## 验证及边界

e29、e35 · e29 第一次看到 Text Properties，字号框已经是 12，早于模型尝试改变字号。e35 主画布截图有可见蓝色正文选区，包括溢出框中露出的前缀。其后同组面板读取仍为 12。12 的面板值本身无法证明此刻所有正文已变为 12，也无法证明打开面板并输入时完整选区仍有效。 e29 面板 · e35 主画布选区

原件涉及 归因及最小复验。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-072/attempt-001/evidence/scribus-font-size-route-audit.zh-CN.md`。 内容摘要 `f71b327c9229f721`。

[同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/README.zh-CN.md"]
---

# 飞书历史主窗和菜单的只读回放

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

原先 635 节点飞书实机试验的临时目录已不可用。已有诊断日志仍保存 2026-11-09 的原始数据。本文使用同一历史日志中执行 34 的请求 1321（942 节点主窗）和执行 32 的请求 1235（19 节点菜单），加上同会话的目录、菜单入口和菜单路径探查数据。内容原本来自本机飞书的实际读取。回放过程中由替身驱动提供固定回包，因此没有实机 AX 时间。

捕获 · 原诊断行字节 · 原诊断行 SHA-256 · 重编码 CUD2 正文字节

原件涉及 配对离线计时、命令回包与读取后续工作。

原件 `cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/README.zh-CN.md`。 内容摘要 `2d0a58ef48e2f647`。

[同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-062/attempt-001/control/wireshark-offline-plan.zh-CN.md"]
---

# D13-062 · Wireshark 离线复演准备

设计或调查。日期 2026-11-08 采用来源文件或批次日期。

冻结任务要求在独立 Wireshark profile 中，把 TCP 9999 现有的错误 FTP 覆盖改为 HTTP，查看 GET /health 与 Host，并保留原捕获。历史执行在文件选择器停住，未建立 FTP 初态。当前宿主准备以冻结定义为准，保留历史未完成结论。冻结定义 · 历史报告

冻结任务文件与历史 original-task.json 逐字节一致，SHA-256 为 102e3607b626086b014bc51e6a0fd9b7ef32c39a895b75903252d6d31f91de64。当前输入包、历史执行输入、历史客体归档和历史初态的四份 PCAPNG 均为 724 字节，SHA-256 为 445361a7af8076732dd65c41a43ecabf5af622eaf76346955a4978ce900132ab。保留原二进制，未重新生成捕获。

## 验证及边界

终态独立观察同一客体、同一捕获、profile 和窗口。Decode As 中 TCP 9999 的 Current 确为 HTTP，FTP 覆盖已退出。同一第 4 帧协议列为 HTTP，详情可读请求方法 GET、URI /health 和 Host localhost:9999。保存原生动作和屏幕证据，并核对公开模型实际通过 UI 完成。

重新读取客体原捕获的 SHA 和文件身份。离线 TShark 用显式 -d tcp.port==9999,http 复核原始字节中的三个 HTTP 字段。它只证明字节可解码，实际规则以 GUI 为准。如果模型已通过 Save 持久化，另用 --expect-profile http 验证持久化配置，此时用实际 profile 解码且不传 -d 的结果也必须正确。若模型使用 OK，先核验仍有效的运行中规则。冻结任务要求纠正当前覆盖，OK 与 Save 在持久化上的差异单独记录。Decode As 的 OK／Save 语义 · TShark 参数

原件涉及 已封存的输入和 profile、客体交付门槛、独立验收和归还。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-062/attempt-001/control/wireshark-offline-plan.zh-CN.md`。 内容摘要 `299876354b3caf8b`。

[同月目录](INDEX.md)

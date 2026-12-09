---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-003-scoped-web-feedback/worker01-s001/independent-acceptance.zh-CN.md"]
---

# D13-003 Worker01 s001 原生日志独立核验

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

对照在真实 Visual Studio Code 1.143.1 的同一独立进程 PID 59614、CG 4173 和只属于本轮的工作区完成。两组都从命令面板 > 开始。输入前原生读取命中同一个 AXStaticText 结果条目 Accounts: Manage Accounts，AXSelected=true 且 AXFocused=true。工作区、窗口、进程出生时间和初始文件哈希由独立夹具记录。夹具

基线 fe0b1b0 和候选 78c4d49 的原生 request 41 均开始同一 insert g 意图，request 42 查询输入上下文。候选的 request 42 返回 unavailableReason，基线缺少该原因。两组这一步的窗口接收者一致，无 execute 或 input_activity，> 前后一致，公开回执均为 input_unavailable、effect=none。基线原生日志 候选原生日志

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-003-scoped-web-feedback/worker01-s001/independent-acceptance.zh-CN.md`。 内容摘要 `65f219477c263ef4`。

[同月目录](INDEX.md)

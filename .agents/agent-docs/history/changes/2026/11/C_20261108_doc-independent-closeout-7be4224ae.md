---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-002/evidence/independent-closeout.zh-CN.md"]
---

# D13-060 · Wireshark Expert Information 原任务第二次实跑

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01，2026-11-08 14:59:03–15:04:44 UTC，源码 28549a5abefdcbbda8a81f9a4d3451faf61ad9a7、签名驱动 81a2989efb5ce4e0961b9131fa178e8eacc612b0162106de3a6509a1f9fd2af3。真实 Wireshark 4.6.9 与 VS Code 1.143.1。初态已独立确认正确原抓包路径、空过滤、7 帧、Frame 1、Expert 未打开、Code 空笔记工作区。本次按批准固定原生全局输入为 false；第一轮的 b4/5fa 可显式全局输入。公开冻结提示仅切换本轮绝对路径。 初态

第一项失败。e6 实际展开了 Expert 重传摘要，具体子行清楚显示编号 5；e10 右键此子行，e11 和 e12 经元素 API 打开并点击 Apply as Filter → Selected。原生 req214、req237 均已派发。e12 主窗实际绿色过滤 tcp.analysis.retransmission，仅显示第 5 帧，详情为 Frame 5。原轮同一级菜单项发生 stale_target 且未派发。本轮实际观察证明从 Expert 应用过滤成功，缺少具体包子行选中后、应用过滤之前的独立主窗跳转证据。 Expert 展开 · 过滤及帧详情

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-002/evidence/independent-closeout.zh-CN.md`。 内容摘要 `1c99571ded0c2d71`。

[同月目录](INDEX.md)

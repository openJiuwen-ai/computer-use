---
topics: ["target-binding"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-045/attempt-001/evidence/firefox-optional-address-receiver-forensics.zh-CN.md"]
---

# D01-045 可选地址栏替换与聚焦复盘

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

这三次是模型结束后的独立操作者调用。实际 Firefox 159.0.1、SDK 726d8b4、驱动 2168d4a5、私有 Firefox PID 50767 与 CG 10313 均与本轮设置验收一致。主任务的两个正式判据和作用域均通过。此记录单独追踪可选终态再导航。 正式评分 · 收尾

terminal-ui/02，打开新标签后对地址栏 Element 21 替换 · t36，req64/72/80/88 为 prepare_receiver，SDK 操作 5.839 秒。四次 AXFocused=true 原生返回 0，只有准备，无地址文本或按键／鼠标派发。 · 五次 inputContext req57/65/73/81/89 均为同一粗粒度 t2，目标 AXFocused=false、值 ""。 回包 · 原生日志

原件涉及 同一个 AX 动作为何调用四次、最小下一步。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-045/attempt-001/evidence/firefox-optional-address-receiver-forensics.zh-CN.md`。 内容摘要 `5daa7a6dcfd8978a`。

[同月目录](INDEX.md)

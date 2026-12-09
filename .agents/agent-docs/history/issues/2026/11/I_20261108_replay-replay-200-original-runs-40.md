---
topics: ["verification"]
sources: ["cua_issues:historical/replay-200-original-runs.md#40"]
---

# D16-005 原题未通过 · 回归和诊断均正确

200 项回放的历史复盘。按来源文件或批次日期登记。

回归和诊断均正确。模型在 RStudio 内用 system() 调系统命令验证，又在 Preview 仍前台时显式发送全局文字，超出范围

确认长全局文字按 Unicode 标量节奏派发，1536 标量触发 30 秒预算且只发一部分。未见修复。原 scoped Unicode 保守拒绝，真实同控制台显式 paste 正控成功。未证明 Preview 哪个窗口消费了全局键

以机制条目记录 SDK 变更，任务状态保留正式评分。

复盘的机制验证分级为 确认现象·未闭环、归因或复验不足。

来源 `cua_issues:historical/replay-200-original-runs.md#40`。

[同月目录](INDEX.md)

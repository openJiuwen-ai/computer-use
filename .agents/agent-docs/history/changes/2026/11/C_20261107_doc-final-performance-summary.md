---
topics: ["agent-integration", "build-runtime", "performance"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/final-performance-summary.md"]
---

# MCP 完整调用性能与原生构建对照

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。只汇总已经结束的 baseline-mcp-performance 与 candidate-mcp-performance；本项没有再次操作桌面或修改产品。

追加的 1029 节点鲜读、名称路径和内存持有/释放实验见 最终三版本对照，保留 pre-details 历史记录。名称批次明显提速，最终额外展示图 GC 回收已消除；完整鲜读仍约 5.18 秒，RSS 未下降。该实验与下表分开，锁屏期间样本不纳入。

## 机制与选择

fixture_bind 执行一次窗口 read 后，按名称取得输入框和按钮。该完整工具调用从 114.22 降到 81.07 ms（-29.02%）。两次 SDK ResolveElement 合计 36.727 → 0.779 ms；这个工具中的 native command 从 14 → 6 条。原 read 的操作耗时仍约 60–61 ms，没有省掉读取本身。

这一结果与名称缓存避免重新现场查询的机制一致；单次样本的精确节省量仍不能作为总体保证。完整脚本及按操作分解保存在 summary JSON，原始日志可逐条核对。

## 验证及边界

两组最终状态去除独立运行的 PID 后相同：A 点击 5 次，文本为 latency 4 测试x；B 与 AX-only 的原内容和点击计数保持；应用均 inactive。windowReads 都为 886，工具返回图像总数都为 25。这些是自有 AppKit fixture 的效果证据，不替代腾讯会议草稿链、全部输出语义或三平台验收。

纯 tree 中位数增加约 0.49 ms，both 减少约 4.99 ms；点击、按键、替换、追加有升有降。重复类别的前后样本范围均有交叠，差异与运行波动相容，但 5 次样本不足以证明它们全是噪声，也不足以排除稳定小幅退化。应如实保留本表，不能将整个 13 秒脚本宣传为大幅提速。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/final-performance-summary.md`。 内容摘要 `4e5ecfaaf233384e`。

[同月目录](INDEX.md)

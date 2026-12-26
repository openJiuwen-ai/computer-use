---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-049/attempt-001/evidence/dbeaver-grid-filter-causal.zh-CN.md"]
---

# D13-049 结果网格筛选的实际调用因果

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 的自有 DBeaver 26.2.3 为 PID46817，主窗 CG10147。实际 SDK 515904f、签名驱动 2168d4a…。运行在 21:43:23.497Z 正常结束。下文 eN 是上游 MCP executionId，含一条独立准入读 e1。模型工具顺序和 MCP 编号并不等同。原生日志 SHA fe7d0e9b80ba6f3ddde5cf18b896d8affa6757449a2c0ceb93aba856a5ab92f7，模型日志 SHA 34be42c15738456a61cffa37ec49adc4105794c66ad6f70784f130333246fc8a。

e18 → e19 · req408 用 AXPress 执行 SELECT * FROM employee;。自动观察为 AX tree unchanged，未交付网格图。紧随的明确 both 读在图中见 6 行、未启用列筛选，编辑器是完整 SELECT。 · 此次自动树观察没有提供结果网格所需证据。e19 是有效且必要的观察，单凭 e18 回执无法判断查询结果。

## 机制与选择

Worker01 的自有 DBeaver 26.2.3 为 PID46817，主窗 CG10147。实际 SDK 515904f、签名驱动 2168d4a…。运行在 21:43:23.497Z 正常结束。下文 eN 是上游 MCP executionId，含一条独立准入读 e1。模型工具顺序和 MCP 编号并不等同。原生日志 SHA fe7d0e9b80ba6f3ddde5cf18b896d8affa6757449a2c0ceb93aba856a5ab92f7，模型日志 SHA 34be42c15738456a61cffa37ec49adc4105794c66ad6f70784f130333246fc8a。 派发版本 · 原生日志 · 模型日志

## 验证及边界

Worker01 的自有 DBeaver 26.2.3 为 PID46817，主窗 CG10147。实际 SDK 515904f、签名驱动 2168d4a…。运行在 21:43:23.497Z 正常结束。下文 eN 是上游 MCP executionId，含一条独立准入读 e1。模型工具顺序和 MCP 编号并不等同。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-049/attempt-001/evidence/dbeaver-grid-filter-causal.zh-CN.md`。 内容摘要 `ee3309374661d54a`。

[同月目录](INDEX.md)

---
topics: ["agent-integration"]
sources: ["cua-docs:agent-prompt-and-tool-feedback-implementation-20261104.zh-CN.md"]
---

# 静态提示词与 SDK/MCP 返回优化：实施及交付核查

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

ComputerUseError.next、ObservationError.next 及 ObservationGap.next 已删除；生成错误和缺口的调用点同步迁移。TextPage.next 仍是分页游标。

错误展示具体原因、效果以及已有的输入派发、准备、清理和全局输入／前台恢复事实。取消、超时、worker 退出分别保留代码是否已发送、完成状态、清理状态和此前输出。

## 机制与选择

日期：2026-11-04，Asia/Shanghai。

对应更新后的提案及 GA 实施方案。本轮完成提示和返回的代码修改，并核对最终送到模型端点的完整请求。真实多模态模型的任务轮次、首次成功率和耗时收益仍需后续任务对照测量。

## 验证及边界

全量 tests/unit_tests · 1292 passed，86 个 subtests passed；11 条依赖弃用警告

收尾后复验 MCP / Agent · 99 passed，11 个 subtests passed；覆盖最终 reset 返回与新增原始 MCP 证据记录

原件 `cua-docs:agent-prompt-and-tool-feedback-implementation-20261104.zh-CN.md`。 内容摘要 `1e84062d4af16d04`。

[同月目录](INDEX.md)

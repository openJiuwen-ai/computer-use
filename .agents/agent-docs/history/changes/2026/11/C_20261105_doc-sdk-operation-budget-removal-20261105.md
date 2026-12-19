---
topics: ["performance"]
sources: ["cua-docs:sdk-operation-budget-removal-20261105.zh-CN.md"]
---

# 移除性能优化引入的统一操作硬截止

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

2026-11-05。用户要求核查性能优化是否加入 2000ms 预算，并在确认后删除。基于 develop 的 5142b3dd5b9aae6064457371882492b5d4aedc4e 实施。

f27cc8b 在 computer_use_engine/session/operations.py 引入统一 SDK 操作预算，最初为 1000ms；3a449cf 将完成预算改为 2000ms，并保留 1000ms 延迟目标。公共控制器、原生调用及观察呈现共享这个硬截止。

## 验证及边界

相关定向测试 107 项通过；完整 Python 单元测试 1807 项通过。新增回归覆盖超过两秒后的操作检查、原生剩余时间及取消，以及超过两秒后 MCP 仍交付完整树与图片。需要模拟整体截止的既有测试改为显式提供期限。

改动文件 Ruff 结果与 HEAD 对比均为原有 34 项，无新增问题；git diff --check 通过。实际导入模块确认来自当前工作仓的 computer_use_engine/session/operations.py，默认 timeout 和 deadline 均为 None。

原件涉及 来源与原假设、本次修改。

原件 `cua-docs:sdk-operation-budget-removal-20261105.zh-CN.md`。 内容摘要 `21b39abe8f9070fe`。

[同月目录](INDEX.md)

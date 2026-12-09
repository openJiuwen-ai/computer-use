---
topics: ["window-observation", "agent-integration", "performance"]
sources: ["cua-docs:mcp-output-budget-draft-20261104.zh-CN.md"]
---

# MCP 观察输出：原调用预算内准备、实际交付时提交

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

日期：2026-11-04。范围：本轮可靠性与性能改造中的展示／交付部分。状态：源码已实现，单元与录制数据验证通过；整个真实任务链的完成率、干扰与每操作 1 秒要求仍由主验收决定，本文不据局部 CPU 数字宣布达标。

源码边界：工作分支 codex/reliability-latency-20261104，基线 HEAD 6ad4bc05e60c767434a90e6f02de4059d0135987，本文实现属于该工作区未提交增量。本文没有发起原生／UI 操作；驱动版本及真实链证据以主验收的 manifest 为准，不能用该 HEAD 冒充已运行驱动版本。

## 验证及边界

.artifacts/reliability-latency-20261104/render-profile/budget-draft-final.log：冻结后 MCP 全目录及相关回归 146 项通过。

tests/unit_tests/mcp/test_incremental_render_work.py：连续 full／changed／unchanged／显式 full；值 0→1→0 的真实交付基线；pending 合并；已过 deadline 的完整 draft 无重渲染、无重算签名仍能正确交付。

原件涉及 必须保持的行为、为什么不能在捕获时缓存最终 diff、当前实现及明确的性能权衡、截止与部分交付、CPU 检查点与尚未覆盖的边界、验证证据。

原件 `cua-docs:mcp-output-budget-draft-20261104.zh-CN.md`。 内容摘要 `1a7307388afc8692`。

[同月目录](INDEX.md)

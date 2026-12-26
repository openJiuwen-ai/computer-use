# 重复执行，或失败后不知道能否重试

把一次业务意图拆开计数。一个工具请求可以包含多个 SDK 调用，一次 SDK 调用可以尝试多条路线，一次手势也可以包含多个系统事件。用控件回调、提交记录或可区分的测试数据确认实际生效次数。

| 证据 | 继续调查 |
| --- | --- |
| 同一 SDK 调用出现两次完整输入 | 找到第一次被判为可重试的位置，核对请求输入、准备影响、确认和清理各自的进度。[进度分类](../../../../computer_use_engine/interaction/write/progress.py) · [重选判断](../../../../computer_use_engine/interaction/write/passes/write_replan_gate.py) |
| 已按下后松开失败、文字只发送一部分、回执中断 | 核对已提交的片段及配对释放。结果未知时保留已知进度，独立检查效果。[文字派发回归](../../../../os_adapter/macos/Tests/NativeTextDispatchProgressTests.swift) |
| 输入完成，回读、验证或清理报错 | 定位首个失败阶段。核对最终回执是否仍表达输入进度和单独的观察或清理失败。[写后观察](../../../../computer_use_engine/interaction/write/request/observation.py) · [清理丢回执案例](../../history/issues/2026/11/I_20261126_cua-0242-followup-stages.md) |
| 多次调用各自产生一次效果 | 对齐模型看见的回执、验证逻辑及下一次请求。检查任务级恢复是否能先核实既有结果。[CUA-0475 三次调用](../../history/issues/2026/12/I_20261208_cua-0475.md) · [宿主与接入](../modules/integration.md) |

## 验收

用可计数的夹具分别注入派发前失败、可能已输入、派发后清理失败。第一组保留原目标和剩余预算，存在合格路线时完成一次。后两组保留实际派发和清理状态，核对没有第二次业务输入。可用 `uv run pytest tests/unit_tests/test_write_execution_boundaries.py` 验证[公共执行边界](../../../../tests/unit_tests/test_write_execution_boundaries.py)。真实任务另查最终提交数。

[操作无效](ineffective-actions.md) · [返回故障定位](INDEX.md)

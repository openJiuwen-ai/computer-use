# 响应慢、长尾和局部超时

先对齐一次完整任务的耗时和模型补救轮数，找到首次明显等待的调用。分别比较同一初态的冷启动与复用会话，记录加载的驱动和构建版本。[运行来源](../development/INDEX.md) · [诊断事件](../../../../computer_use_engine/diagnostics.py)

| 时间花在哪里 | 最小对照 | 证据和回归 |
| --- | --- | --- |
| 启动、准备和采集串行累加 | 固定总期限，只放慢一个准备步骤。核对采集启动时真实剩余时间及已经取得的数据 | [Windows 读取准备](../../../../os_adapter/windows/Sources/Read/Preparation/Pipeline.cs) · [CUA-0008 超时叠加](../../history/bugfix/2026/10/B_20261018_cua-0008-repair.md) |
| 一条局部查询拖慢其他内容 | 仅使一个窗口或字段超时。比较已得到的节点、图像、缺口以及最终交付成本 | [采集](../../../../computer_use_engine/interaction/read/acquisition/) · [窗口捕获预算回归](../../../../os_adapter/macos/Tests/WindowCaptureBudgetTests.swift) |
| 原生返回快，模型收到结果慢 | 分别扩大树深、同级节点数或图像数量。核对表示、编号和宿主输出的耗时与完整性 | [深树投影](../../../../tests/unit_tests/test_read_projection_budget.py) · [宽树取消与交付](../../../../tests/regression/test_compat_read_cpu_budgets.py) |
| 单次耗时正常，任务耗时长 | 统计重复读取、选路和工具调用。定位导致首次补救的误拒、缺失反馈或未确认效果 | [误拒绝](rejected-actions.md) · [重复执行](repeated-actions.md) |

## 验收

保持任务初态、样本和机器可比。记录样本数、典型耗时、最慢调用及所在阶段，同时核对一次调用完成率、输入次数和交付内容。采集超时时还要验证已完成部分的可用性，区分采集预算、结果大小限制与取消。

[CUA-0456 的故障注入](../../history/issues/2026/12/I_20261208_cua-0456-budget-verification.md)只暂停采集服务。两个窗口原先各等近 30 秒，修订后第二次捕获只用剩余的 461 毫秒，整次调用带缺图提示返回原树。这个对照解释了顺序捕获时的等待叠加，其他超时仍需分别定位。

[开发与验证](../development/INDEX.md) · [返回故障定位](INDEX.md)

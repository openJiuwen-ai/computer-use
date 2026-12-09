---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/final-chain-pair-analysis-plan.zh-CN.md"]
---

# 最终腾讯会议名称／ID 配对链：有限采样与离线分析

设计或调查。日期 2026-11-07 采用来源文件或批次日期。

只准备分析方法，不启动 SDK、MCP 或桌面，不修改产品。最终执行由主实施者完成，最新名称链放入 candidate-release-live/，ID 链放入 candidate-release-id/，两条链使用独立 MCP session 和各自新草稿。此前 candidate-final-live/ 保留为不同起始状态／额外读取的历史证据，不算纯 locator 配对成功。大树测量结束前不运行分析脚本，以免 CPU 负载混入真实耗时。

名称版与 ID 版分别在独立 MCP session 重新打开一个测试草稿，采用相同表单初值、目标值、窗口大小／位置和背景应用。两条链的模型可见观察节奏、原坐标步骤、写后观察与关闭方式相同；不得在 ID 版额外提前调用 element(name) 来取得 ID。ID 来自该草稿本轮已交付的观察；后来出现的菜单项使用该菜单本次观察返回的 ID，不复用上一份草稿或上一条链的 ID。

## 验证及边界

可以在真实运行结束后，根据已有返回补写 chain-pair-state.json，不为这个文件额外读取桌面。每条链记录：

新草稿的初次观察文件和工具 label、公开窗口引用、前台采样来源；初始标题／日期／时间／时长／重复／静音值及与另一链的差别。

原件涉及 两条链只改变什么、起始状态与来源证据、分析脚本与输出、同 session 旧尝试的处理。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/final-chain-pair-analysis-plan.zh-CN.md`。 内容摘要 `069a95f784ff6abc`。

[同月目录](INDEX.md)

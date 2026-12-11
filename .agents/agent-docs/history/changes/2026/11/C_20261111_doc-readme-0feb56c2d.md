---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-pipeline-diagnostics-20261111/README.zh-CN.md"]
---

# 通用管线诊断的 Rust 装配

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

隔离候选 e241f3c1… 在 7c65505e… 上迁移 Control 的事件类型选择、字段提取、实际调用及普通管线记录装配。Event 仍是原 Python dataclass，现有工作进程依赖该类型做精准判断。可选诊断的最佳努力异常边界和 CPython 3.11 递归余量探针留在 Python 宿主。快速和普通发送都沿用原注册回调及其事件顺序。

冻结对照包含 14 个回调与字段场景、56 个实测递归深度。初版 ac6ae73c… 在一个深度多传播了 RecursionError。最小回归在冻结版通过、首个候选失败，修订后所有用例逐字节一致。原样 MCP 的 37,813 条管线事件逐字节匹配，只归一化每条时间戳，79 条驱动请求与稳定输出另外核对。56 项聚焦 Python 和 SDK／MCP 各 47 条严格回放通过。 深栈反例 · 修订对照 · 原始日志摘要

## 验证及边界

固定飞书 942 节点录制，SDK 直调和原样 MCP 各 A/B/B/A，每块 3 会话，每臂 6 个样本。原样 MCP 每个样本还检查全部 37,813 条管线记录，输入无实时 AX。最近秩算法下每臂的 P90 与 P95 都是最大样本。

完整窗口 · 7c65505e P50 / P90，ms · e241f3c1 P50 / P90，ms

原件涉及 性能证据。

原件 `cua-docs:evidence/sdk-rust-pipeline-diagnostics-20261111/README.zh-CN.md`。 内容摘要 `d47b5061024633e2`。

[同月目录](INDEX.md)

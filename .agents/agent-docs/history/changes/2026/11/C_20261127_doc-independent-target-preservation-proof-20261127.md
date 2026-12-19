---
topics: ["verification"]
sources: ["cua-docs:geo-a11y-compress/independent-target-preservation-proof-20261127.zh-CN.md"]
---

# 从已采集对象到模型可见入口的形式化验证

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

2026-11-27 · codex/ax-rendering-pipeline · a3f4eb8f 及该工作树既有修改

结论。默认完整正文保留所有独立操作目标的命题为假。 一个 Windows 反例丢失了明确报告 Invoke 的父对象入口；一个 macOS 反例把存在可选行的列表显示得与空列表完全相同。编号仍绑定原对象。这两例在正文里都没有展开提示；从可见父节点的冻结详情都能找回隐藏编号。另记录一个焦点能力边界，以及现有算法中可以单独证明正确的部分。

## 机制与选择

最小形状为窗口 → 无名 UIA Group p → 无名 UIA Group c。父子有不同原生 token、相同的非零矩形，孩子枚举完整，两者均启用。两者均满足现有 Windows 同框规则的属性前提。构造两个世界：

父 p 的完整动作目录 · 子 c 的完整动作目录 · 正确的 Invoke 目标集合

## 验证及边界

SMT-LIB 证明义务 · 从 Rust 语法树生成约束的过程 · 求解器原始输出。Z3 5.4.1 返回 14 个 unsat 和 3 个 sat。unsat 对应指定守卫的反例不存在，或归纳步骤没有反例；3 个 sat 是抽象模型的可满足性对照。机器检查覆盖这些约束，Rust 的其他控制流及库实现没有经过整程序定理证明。

反例的原始帧、绑定、MCP 文本和详情 · 复算过程。附件内均为构造的协议输入。语义判据直接检查原始关系、动作及可写属性；随后另走工作树原生读取、NativeAppReader 正常分配编号、首次 MCP 交付及共享客户端基线。每个输入有不同观察 ID。对比对使用同一会话的编号分配器。没有用测试通过率推断全称性质，也未连接桌面。

原件 `cua-docs:geo-a11y-compress/independent-target-preservation-proof-20261127.zh-CN.md`。 内容摘要 `c5e43c00b7d49d69`。

[同月目录](INDEX.md)

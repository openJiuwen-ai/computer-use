---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-contract5-20261110/92d641c7/README.zh-CN.md"]
---

# 普通快照的坐标空间、边界与源证据装配

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

固定树 92d641c7e49dce57cc1ff622b8d4981cacb82256 由 Rust 计算普通快照的坐标空间路径、可见范围及边界证据。保留缺失路径、重复路径、非有限数、可见祖先、错误作用域的原有处理。组装阶段读取一次源证据，沿用原始拓扑及同一窗口边界。复用原生读取引擎的数值和仿射变换规则。

258 组几何和边界对照与冻结版逐字节一致，SHA-256 为 910c2945378fa6dbf65733283e34876bb1ddc1e65d553d036908f9472f10da6c。191 项定向检查覆盖来源身份、实际 Shotcut 采集的窗口边界、完整与增量交付。全量 Python 3,109 项和 162 个子测试及 Rust 197 项通过，Python 3 项跳过。SDK 和原样 MCP 各匹配 47 条严格请求。 对照生成器 · 检查结果 · 严格回放

原件涉及 普通快照收敛实验。

原件 `cua-docs:evidence/sdk-rust-contract5-20261110/92d641c7/README.zh-CN.md`。 内容摘要 `370ec8d6337824b1`。

[同月目录](INDEX.md)

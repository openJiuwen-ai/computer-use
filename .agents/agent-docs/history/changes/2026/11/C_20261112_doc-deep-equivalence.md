---
topics: ["window-observation", "agent-integration"]
sources: ["cua-docs:evidence/sdk-rust-contract33-20261112/ba02ed27/deep-equivalence.md"]
---

# 极深 AX 树的 SDK／MCP 迁移等价性

研发或验收记录。日期 2026-11-12 采用来源文件或批次日期。

CPython 3.11，冻结 Python 基线树 670551a2f8d2799bdefa641d114563fd3ac493c3，合约 32 的 Rust 树 80dc868451c07f8fed707edd1de2e6580efb7586，合约 33 集成候选树 e6e50208c4f39aac0883cb7c18d640b7607847c2，其扩展 SHA256 48f929afff6dcfc58ab5e9fe758171055a1761f9974e0eb1038b3591d8332a0c。只读取和重放，未操作桌面、修改源码或验收性能。

deep-public-probe.py 复用此前 Linux GTK／AT-SPI 的真实采集协议录带。仅以一条含 451 个元素、450 层边的 AT-SPI 树替换目标节点采集返回，保留根、原始字段、其余请求与响应及所有调用参数。nodes 查询自身允许 maxDepth=1999 和 maxNodes=2000。SDK 以正常 Computer() 调用 app.read(view='tree', full=True).text，MCP 以原有 computer_use 工具执行同一表达式。每个分组的 13 条驱动请求逐条匹配，全部退出码 0。合约 32 和 33 的各组输出 SHA256 相同。

## 验证及边界

保留 Rust 采集及事实图所有权，在普通根的正式准备边界保留冻结普通投影的准备失败合同，包含触发阶段、异常类和原样信息。让该失败经 PreparedBranch.projection 的 FailedPreparation 进入现成的单根未压缩交付，MCP 继续由现有预算规则决定何时延迟。复用已有 Rust 普通投影兼容逻辑时，须先修正 CP311 的错误信息，且确认原生文档路径使用同一失败判定。FieldValues::value 的精确类型快路径与冻结 freeze() 的 _ATOMIC_TYPES 查找、类型检查和迭代器求值顺序不同，是需要核对的原地差异。

在仓根重放合约 33，目标输出目录须不存在。

原件涉及 公开行为、生效边界、已有覆盖、最小改造边界。

原件 `cua-docs:evidence/sdk-rust-contract33-20261112/ba02ed27/deep-equivalence.md`。 内容摘要 `8fb235d45205c120`。

[同月目录](INDEX.md)

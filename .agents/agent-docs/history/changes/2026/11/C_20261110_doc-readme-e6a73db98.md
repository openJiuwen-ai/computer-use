---
topics: ["architecture"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-200249b3/README.md"]
---

# PyO3 0.30.1 与 Program 证书在固定树 200249b3 的复验

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

SDK 源码固定为 200249b3ef0583db10f3f43844cd88e6496bb01d。冻结对照源码为 670551a2f8d2799bdefa641d114563fd3ac493c3。两份补丁都可以直接应用到固定树。驱动、MCP、Agent 和已独立配对的工作流保持固定树原样。隔离变更未写入共享 SDK。

在新增 Rust 文件中重放已审查的 PyO3 API 迁移。独立审查确认两处 Rust 标准错误类型仍用 downcast，PyO3 精确类型与子类转换分别保留。PyO3 0.30 默认声明扩展可脱离 GIL 运行。模块入口显式保留原来的 gil_used = true，标准 ABI 仍拒绝自由线程变体。文档更新沿用固定树上独立配对的发布流程。 迁移脚本 · 补丁路径

## 验证及边界

CPython 3.11.16 在实际扩展上通过 SDK 直调和原样 MCP 各 47 条请求。公开结果、取消和 MCP 稳定事件与冻结对照逐项一致。配对同一个冻结签名驱动构建实际 wheel，干净安装确认加载了本轮扩展。源码和安装的旧审批 10 项均精确匹配冻结 SDK，按原回放约定忽略动态时间字段。 严格回放 · 安装制品 · 旧审批

CPython 3.11 的组包和 Program 单元测试共 131 项通过。 测试日志

原件涉及 发布矩阵。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-200249b3/README.md`。 内容摘要 `8cabd2debe3a098a`。

[同月目录](INDEX.md)

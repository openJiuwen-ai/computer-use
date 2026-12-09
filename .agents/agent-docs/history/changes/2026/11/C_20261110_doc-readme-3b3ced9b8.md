---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-bd705377/README.md"]
---

# PyO3 0.30.1 在固定源码 bd705377 上的复验

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

固定源树 bd7053772680c88384fcb5375819d9a1b705c04b，冻结旧 SDK 670551a2f8d2799bdefa641d114563fd3ac493c3。使用 Rust 1.85.1 和 macOS ARM64 的标准 ABI。在隔离工作目录完成两份可应用补丁。驱动、MCP 和 Agent 文件未纳入改动。 补丁验证 · 改动路径

CPython 3.11.16、3.14.7、3.15.0 都完成原生扩展编译及链接。三者各以同一份冻结请求带执行 SDK 直调和原样 MCP，各精确匹配 47 条驱动请求、公开结果、取消回放和 MCP 稳定事件。Python 3.14／3.15 的离线缓存缺少依赖轮子，补齐隔离环境依赖后完成实际 MCP 测试。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-bd705377/README.md`。 内容摘要 `05325bf1ddbb8b77`。

[同月目录](INDEX.md)

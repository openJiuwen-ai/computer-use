---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-contract5-20261110/356993c9/README.zh-CN.md"]
---

# SDK Rust 迁移检查点 356993c9

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

验证源码树为 356993c950cd2e84922e63bae4713edfaacfd149。与 Windows、Linux ARM64 构建使用的 49fd25651dbd1b20ea06da2e18006151aa3a532c 只相差操作守卫回归测试。冻结基线为 670551a2f8d2799bdefa641d114563fd3ac493c3。平台驱动、MCP 和参考 Agent 源码与冻结版一致。

AX、UIA 和 AT-SPI 角色归一共用 Rust 字典，宿主提供原有 Unicode 大小写语义。

## 验证及边界

Python 3,075 项通过，3 项跳过，162 个子测试通过。Rust 197 项通过。

SDK 和原样 MCP 各 47 条严格回放请求及公开输出相同。生命周期回放的工作中取消、空闲取消和关闭相同，四个故意错序、跳过、重复和提前复用对照被拒绝。 严格回放 · 生命周期回放

原件涉及 迁移内容、功能验证、Windows x64 实机、尚需完成。

原件 `cua-docs:evidence/sdk-rust-contract5-20261110/356993c9/README.zh-CN.md`。 内容摘要 `d99eaa447f3bd53e`。

[同月目录](INDEX.md)

---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/mcp-write-latency/README.md"]
---

# 冻结 MCP 回放的写入和读写时延

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

在同一台 macOS arm64 主机（Mac17,8，macOS 26.6.1，CPython 3.11.16）对照冻结 Python SDK 670551a2f8d2799bdefa641d114563fd3ac493c3 与 Rust 候选 bd7053772680c88384fcb5375819d9a1b705c04b。两版使用各自的 release 扩展。Git 树对比显示平台驱动、MCP 和参考 Agent 源码相同。加载路径、扩展指纹及冻结回放和替身驱动指纹均在 report.json。

先运行一对冒烟和两对预热，再串行测量 32 对。每对使用同一输入记录，基线先行和候选先行交替。每轮使用新 MCP 会话及工作进程，排除初始化和替身驱动配置的单独调用，保留各命名操作的原顺序。真实桌面及 AX 不参与这组双节点合成回放。客户端使用单调时钟计 MCP 工具调用往返，另记录工具元数据的执行时长。P50 取中位数，P90、P95 取最邻近秩。组合行先按会话相加再求分位。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/mcp-write-latency/README.md`。 内容摘要 `0f2c91b211a9a0e4`。

[同月目录](INDEX.md)

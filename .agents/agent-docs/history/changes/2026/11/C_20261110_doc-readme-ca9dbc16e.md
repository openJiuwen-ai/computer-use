---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/sdk-rust-launch-reply-20261110/README.zh-CN.md"]
---

# Rust 启动回包和原生操作声明准入

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python SDK 源码树为 670551a2f8d2799bdefa641d114563fd3ac493c3。专项基于集成树 200249b3ef0583db10f3f43844cd88e6496bb01d，最终树为 3302257d762d88e7ba958bdaf93de084373b5cf7。Rust 1.85.1 构建的 macOS ARM64 CPython 3.11.16 扩展 SHA-256 为 27e2e90631f40acba28999b3315b18c7e1010b64a6025c8b1a4585dc5009996d。

inspect launch 在 Connection 直接进入 Rust 校验。顺序沿用冻结版，先校验外层和内层结构，再校验原语通道、就绪和准备条件、动作和点击声明，最后要求其为启动原语。独立原语和点击声明校验的 Python 入口调用 Rust。动态单元表、准备条件的读取时机、原始映射的取值语义及 Python 数据对象行为保留。已有输入上下文校验复用原语的附加规则，仍沿用它原来的基本校验。

原件 `cua-docs:evidence/sdk-rust-launch-reply-20261110/README.zh-CN.md`。 内容摘要 `fa68301fe8bef5ce`。

[同月目录](INDEX.md)

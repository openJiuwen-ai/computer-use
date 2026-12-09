---
topics: ["input-routing", "build-runtime", "verification"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/macos-arm64-pyo3-0301/README.zh-CN.md"]
---

# [macOS] macOS ARM64 标准 CPython wheel 验证

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

专项候选源码树为 b05a55ee4b1812a129f56345b63e18ac2c05e2d1，来自集成树 c1003b67bfdd50f6eae61a9e91b8c7cdb7ea30cb 的 PyO3 0.30.1 迁移补丁。Rust 使用锁定的 1.85.1。每个 ABI 使用对应的 CPython 解释器独立构建和链接，无 abi3 或自由线程 ABI。记录是该专项候选的证据，后续合并改动须重新验收。

验证主机为 macOS 26.6.1 ARM64；五个扩展的 Mach-O 最低部署版本均为 14.0，和 wheel 标签一致。见 Mach-O 记录。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/macos-arm64-pyo3-0301/README.zh-CN.md`。 内容摘要 `aef5d3e7f296ef76`。

[同月目录](INDEX.md)

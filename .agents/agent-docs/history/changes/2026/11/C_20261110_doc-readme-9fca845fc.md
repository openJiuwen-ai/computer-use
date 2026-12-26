---
topics: ["input-routing", "build-runtime"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/release-abi-matrix-655b02f7/README.md"]
---

# GitCode SDK wheel 发布矩阵修复

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

以固定源码树 655b02f713002a3786011fd5a0a8c12b12c962ce 为对照。冻结基线的 Windows 和 Linux 预编译 wheel 使用 py3-none 标签。在 Rust SDK 扩展改用解释器专属 ABI 后，原流水线仅构建 CPython 3.12，其他受支持解释器无法安装对应平台的流水线 wheel。

两条流水线现在都要求 macOS ARM64 CPython 3.11，以及 Windows x64、Linux x86_64 各自的 CPython 3.11 至 3.15，共 11 个 wheel。定时流程每个平台仍只构建一份驱动归档。Windows 的五个 SDK ABI 任务限制为每次一个，以匹配共享原生构建机。SDK-only 流程构建当前源码的 SDK 归档，再从历史制品按平台复用驱动归档。各目标驱动归档的名称和指纹相同。 流水线演练 · 11 个 SDK 制品名 · 五个驱动目标指纹

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/release-abi-matrix-655b02f7/README.md`。 内容摘要 `6a195bc50c10d6e2`。

[同月目录](INDEX.md)

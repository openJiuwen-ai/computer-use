---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/macos-intel-cp311-rosetta-9c14a086/README.md"]
---

# [macOS] 固定候选 9c14a086 的 macOS Intel Rosetta 安装验收

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

固定树 9c14a0862e9e4a4b53134983e838b3639bfd594e，源码归档 SHA-256 为 178b719f6aeed3c9e0d226489aaefe0ef77f63cefd48e99db11ca1c94ee97c86。Rust 扩展使用该固定源在私有 Rust 1.85.1 工具链构建。SDK 和驱动均为实际 x86_64 Mach-O。

从 Python Software Foundation 官方安装包验证 Developer ID 与 Apple 公证，仅解包到私有目录。提取 Intel slice 后原 slice 代码签名仍可验证。通过私有进程的动态加载路径使用包内原 framework 与 OpenSSL dylib。CPython 3.11.9 本身和子进程均为 x86_64，安装进程确认 sysctl.proc_translated=1。没有安装系统包或改变系统设置。 Python 签名 · Python 运行时 · 实际安装

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/macos-intel-cp311-rosetta-9c14a086/README.md`。 内容摘要 `b590fb4b176de79b`。

[同月目录](INDEX.md)

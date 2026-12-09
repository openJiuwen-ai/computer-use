---
topics: ["build-runtime"]
sources: ["computer-use:PACKAGING.md", "document-revision:2bb47ea64fd329161c8b341be5fa50c1b8a05372"]
---

# 开发打包

研发或验收记录。日期 2026-12-08 采用Git 提交日期。

从源码生成、安装和验证单个平台的 wheel，请按源码构建指南操作。若还需生成源码发行包（sdist），在该指南第 2 步的最后一条命令中省略 --wheel。

正式发布使用经过校验的驱动和 Rust 制品。wheel 包含使用 CPython 3.11 稳定 ABI 的无障碍读取扩展。同一个平台和架构的 cp311-abi3 wheel 支持标准版 CPython 3.11–3.15。

原件涉及 macOS 官方发布签名。

原件 `computer-use:PACKAGING.md`。 版本 `2bb47ea64fd329161c8b341be5fa50c1b8a05372`。 内容摘要 `ea2bc3b417aee579`。

[同月目录](INDEX.md)

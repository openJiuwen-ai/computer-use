---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/sdk-rust-startup-20261110/README.zh-CN.md"]
---

# Rust SDK 驱动启动故障和冷启动对照

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

macOS ARM64 实机对照了冻结 Python 树 670551a2f8d2799bdefa641d114563fd3ac493c3、原 Rust 直启候选及专项树 87348167d402742221879da456a4b9c8c0931154。专项 Rust 扩展 SHA-256 为 9de9893a35424a120a03860f5f8d1fe7f4672054fa96bd9ba414ce0007ca784d。

冻结 SDK 在 POSIX 创建启动子进程并映射通信描述符，然后在子进程中执行驱动。覆盖路径不存在、不可执行、格式无效或 PATH 查找失败时，真实 exec 错误进入子进程 stderr，调用方收到 hello 阶段的失败。此前候选从进程创建 API 直接拿到系统错误，跳过了公开的子进程诊断和一次失效回调。安装路径本身不存在属于启动前校验，冻结实现只失效一次，并在调用方处理返回的同一异常时执行回调。

原件 `cua-docs:evidence/sdk-rust-startup-20261110/README.zh-CN.md`。 内容摘要 `b4f3010444517380`。

[同月目录](INDEX.md)

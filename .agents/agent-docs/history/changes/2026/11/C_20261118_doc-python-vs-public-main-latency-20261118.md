---
topics: ["window-observation", "performance"]
sources: ["cua-docs:python-vs-public-main-latency-20261118.zh-CN.md"]
---

# 纯 Python 公共端与当前公共 main 的多应用读取时延

研发或验收记录。日期 2026-11-18 采用来源文件或批次日期。

2026 年 11 月 18 日重新采样。基线为公共仓 Rust 读取合入前的 c132af8f，其公共端源码没有自定义 Rust 读取模块。本次公共 main 固定到 55d7c3a3。两版使用同一 CPython 3.12.14，在 macOS 26.6.1 ARM64、Mac17,8 上执行，各自构建对应源码的 Release Swift 驱动，当前 main 的读取扩展为 Release Rust 1.85.1 产物。 版本与构建指纹

本次比较两个交付版本的整体读取效果，差值包含 Rust 迁移及随后进入 main 的驱动发布、编码和诊断优化。此前腾讯会议空白表单的 670551a2 冻结版已带早期 Rust 加速，不作为本次纯 Python 基线。 此前对照

原件涉及 采样口径、实机完整树展示、实机默认 diff、实机截图、当前 main 的系统 AX 拆分、同一份历史回包的 SDK 与 MCP 对照。

原件 `cua-docs:python-vs-public-main-latency-20261118.zh-CN.md`。 内容摘要 `a82c87478de06537`。

[同月目录](INDEX.md)

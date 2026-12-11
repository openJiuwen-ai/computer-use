---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-input-context-reply-20261110/README.zh-CN.md"]
---

# Rust inputContext 回包准入

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

专项源码树 3f2c8c9ad4673f8ef3d7d195ca21b1d3856d5d08，以集成树 ecbb6465d580a262e4b60568970070b07d8821a8 为底。macOS ARM64 CPython 3.11.16 原生扩展 SHA-256 847b5c9be112a7c882fe4d06601386cf8658c8e95bece4f746e3b50db9533a94。对照的冻结 Python SDK 树为 670551a2f8d2799bdefa641d114563fd3ac493c3。

连接在 stdout 回包准入阶段直接调用 Rust inputContext 解码器。Python decode_execution_result 对该类型走同一个原生函数。Rust 复用 inspect 请求的执行器、接收者和选择依据结构，并保持回包专属的顺序。先完成所有字段校验，再检查目标绑定和当前接收者路径、选择依据、关联对象及执行器，最后检查原语和点击能力。遗漏字段和显式 null 的区别保留。准入失败继续按原连接错误和异常原因发布，成功诊断在准入之后。

原件 `cua-docs:evidence/sdk-rust-input-context-reply-20261110/README.zh-CN.md`。 内容摘要 `8663f444d1bd4c32`。

[同月目录](INDEX.md)

---
topics: ["input-routing"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/native-inspection/README.md"]
---

# SDK Rust 迁移原生输入检查

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结基线为 Git 源码树 670551a2f8d2799bdefa641d114563fd3ac493c3。本分段为 7f3df75326f9eb4d94f776c784edfdc06c8bd2e0，从已通过回放的写入回执分段 b4db02085812a969fd9fa423d3967685ccd3efbd 派生。平台驱动、MCP 和参考 Agent 与基线相同。调试扩展为 macOS arm64 CPython 3.11，见 扩展指纹 和 文件范围。

SDK 用 Rust 准备输入检查查询，保留目标身份、当前接收者、执行器、接收者关系、语义依赖与驱动能力的先后顺序。Python 宿主保留单次异步请求以及原 task、上下文和取消。Rust 在收到原协议层校验过的回复后，按旧顺序比对回显、点击契约和原生选择支持，再组装原有的 Facts、Primitive、点击提议和 InputContext 对象。传入的执行器和接收者对象继续按原身份交回。没有增加驱动请求、JSON 转换或每个 primitive 的 Python 到 Rust 往返。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/native-inspection/README.md`。 内容摘要 `34ad4aa6d56e1194`。

[同月目录](INDEX.md)

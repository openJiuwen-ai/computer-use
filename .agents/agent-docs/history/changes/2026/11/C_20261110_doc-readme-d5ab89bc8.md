---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-inspect-request-20261110/README.zh-CN.md"]
---

# Rust inspect 请求校验

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

专项源码树 e3af9bf82c19fae890c8b3bfc4f25e7f41279c3d，macOS ARM64 CPython 3.11.16 原生扩展 SHA-256 8fe89248c890285446212f20043a6ccae813819501590fa72283055cb8730ea4。冻结基线为 Python SDK 树 670551a2f8d2799bdefa641d114563fd3ac493c3。

13 种 inspect 请求的结构和跨字段校验均由 Rust 执行。decode_inspect_query 的 Python 导入入口转调同一原生实现，连接直接调用原生函数。输入和输出继续保留原有标量类型、字段顺序、校验顺序和 SchemaError.issues。Rust 在绑定边界使用 CPython 的字符串与集合操作，保留代理码点和调用方子类的取值、哈希及字符串语义。

原件 `cua-docs:evidence/sdk-rust-inspect-request-20261110/README.zh-CN.md`。 内容摘要 `4a1ca8eccea3282c`。

[同月目录](INDEX.md)

---
topics: ["architecture"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-bd705377/certificate-review.md"]
---

# Program 运行时等价审查

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

以固定源码树 bd705377 为对照。12 个参与摘要的文件中，4 个 Python Program 文件和 6 个 Rust Program 文件的原始字节一致。Cargo.toml 和 Cargo.lock 改变以接入 PyO3 0.30.1。审查的物理摘要为 d08ed5df2d91d2b21e5ecb242ba63060c355cc2c37c3cdbc86f60ff79505c6fe，原证书固定摘要为 0fe5c723382d9d0f9a3da05def5f19cc0b6a643447cc74adc5ca99e5db05deed。逐文件摘要保存在 program-runtime-fingerprints.json。

三个目标 ABI 的未签发版均拒绝了复制的旧批准，并在复制库保留 definition_changed 和失效证据。各自按新运行时身份建立批准时，十种场景的调用结果、事件和 SQLite 历史与冻结对照相符。预审比较去掉了由运行时身份派生的 implementation_sha256、definition_sha256 和 packet_sha256。三种 ABI 之间这些摘要和其余结果本身也一致。正式证书复验从原样旧库读取并恢复逐项比较，仅去除原回放约定的时钟字段。旧批准证书在原固定树及未签发隔离树保持字节一致。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/pyo3-bd705377/certificate-review.md`。 内容摘要 `e74037c25ad1d831`。

[同月目录](INDEX.md)

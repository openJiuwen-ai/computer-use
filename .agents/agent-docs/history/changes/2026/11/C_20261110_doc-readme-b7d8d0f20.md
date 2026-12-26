---
topics: ["target-binding", "window-observation"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/image-hit/README.md"]
---

# Retained image hit and membership signature in Rust

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

Compared frozen original SDK 670551a2f8d2799bdefa641d114563fd3ac493c3 with isolated combined source tree 32017212e5dff0d46f48f80b69b10d0da84e4133. The extension was built for macOS ARM64 with Rust 1.85.1 against CPython 3.11. Exact hashes are in sha256.txt.

Rust now selects and maps the captured image piece and computes the membership signature. The same Python numeric operators retain precision, negative/nonfinite behavior, boundary tests and floor semantics.

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/image-hit/README.md`。 内容摘要 `12b4c01eeeb37a78`。

[同月目录](INDEX.md)

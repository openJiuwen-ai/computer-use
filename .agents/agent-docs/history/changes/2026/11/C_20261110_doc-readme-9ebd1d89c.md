---
topics: ["architecture"]
sources: ["cua-docs:evidence/sdk-rust-program-approval-continuity-20261110/README.zh-CN.md"]
---

# Program v1：从 Python SDK 到 Rust SDK 的既有批准

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结旧 SDK 树 670551a2f8d2799bdefa641d114563fd3ac493c3 和 Rust 候选树 3086c2503b524a2e2dd5efb01c6ac01cc217af62 在同一 CPython 3.11.16 下读取旧 SDK 自己建立的 SQLite 记录。没有使用真实批准数据库或执行桌面动作；测试程序只报告一次本地检查。

同一份 program.py 与同一 manifest 在旧 SDK 得到运行时摘要 9a8305771caa1aeb866581c736d84b0dcdbbe61c2dedeb32ef476f936bb3596a，原 Rust 候选得到 61545635a7329d17a2f4bea1b02b453b15f35d9786682045d55ad97c018be425。原因是旧 Artifact.read 对四个 Python 文件原字节分别做 SHA-256，再对规范 JSON 摘要表取 SHA-256；Rust 读取了修改后的四个接口文件，并把六个 Rust 文件纳入摘要。

原件 `cua-docs:evidence/sdk-rust-program-approval-continuity-20261110/README.zh-CN.md`。 内容摘要 `74eb7d648c8b1e1e`。

[同月目录](INDEX.md)

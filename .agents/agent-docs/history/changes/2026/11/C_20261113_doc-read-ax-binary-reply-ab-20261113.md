---
topics: ["window-observation"]
sources: ["cua-docs:read-ax-binary-reply-ab-20261113.zh-CN.md"]
---

# [macOS] macOS 无障碍树回包 CUD2 与 JSONL 对照

研发或验收记录。日期 2026-11-13 采用来源文件或批次日期。

2026 年 11 月 13 日，在 Apple Silicon 上用 PR #23 的 4eb967a5 SDK 和相同的 Rust Release 扩展做离线对照。候选复用 efficiency-rust@90ffb4bf 中的 CUD2 Swift 编码器。SDK 在握手确认能力后，仅为交给 Rust 读引擎的 inspect(nodes) 请求携带 observationFrame: "pooledDense"。请求仍是 JSONL，协商后的大树成功回包使用有长度的 CUD2 帧。回放中的目录、握手、操作开始与结束、菜单小回包和其他节点回包走 JSONL。

Swift 计时从同一份已发布的原生记录开始，按顺序轮换，预热后各 20 组。CUD2 从当前发布记录适配包括将历史记录转回旧编码器使用的类型表示。已具备类型表示的封帧数字单独列出。SDK 各 24 组交替，解码包含读信封、解析和提取查询事实。到快照可用还包含作用域校验、续页准入和快照构建。计时不包含系统 AX 采集、Swift 发布图构造、管道传输和最终渲染。环境为 macOS 26.6.1、Swift 6.4.2、CPython 3.12.14、Rust 1.85.1。逐样本 Swift 计时 · 逐样本 Rust 计时

原件 `cua-docs:read-ax-binary-reply-ab-20261113.zh-CN.md`。 内容摘要 `214af64ab1976705`。

[同月目录](INDEX.md)

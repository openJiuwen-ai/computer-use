---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-contract5-20261110/fallback-audit-42668902.md"]
---

# Rust SDK 生产执行路径审查

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

本次静态审查固定在候选源码树 4266890210ce43f95d938386e3ba30f195bc6685，扩展 SHA-256 为 826bdcd2278907156c6672be1b3e25953dd38aa35e1cb5d813f66e8ca38ff1bf。另外核对了后续树 dc868595ac65227c3d1553064261672ad839c4af 对部分问题的变更。下文路径和行号均指固定源码，除非另有标记。生产入口调用图用于判断执行归属，回放结果用于判断行为是否一致。 迁移方案

P0：Windows 和 Linux 正常读仍进入 Python 展示、编号和差分。 正常读请求只有 macOS 的原生读实现才设置 native_read=True。Windows 和 Linux 将协议事实归一为 SemanticSnapshot，由 Python 会话分配编号、准备压缩树并渲染正文及详情。在前后树均为该表示时，基线和差分都走 Python 计算。仅一端包含 Rust 比较树时才进入 Rust 差分。这些都是正常公开调用会选中的分支，Rust 传输和原始语义转换已接通并不会改变此处。迁移时应成批覆盖引用身份、正文和详情，再以完整读和有变化／无变化两次读验证同一份 Rust 所有的基线。

原件 `cua-docs:evidence/sdk-rust-contract5-20261110/fallback-audit-42668902.md`。 内容摘要 `5671abc8ec16b4a3`。

[同月目录](INDEX.md)

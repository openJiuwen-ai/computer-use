---
topics: ["window-observation"]
sources: ["cua-docs:sdk-rust-read-only-plan-20261112.zh-CN.md"]
---

# SDK 仅迁移读取管线到 Rust 的方案

设计或调查。日期 2026-11-12 采用来源文件或批次日期。

建议从目标 develop 新开分支，先交付 macOS 的 Rust 读引擎。Python 继续运行 SDK 的读写编排，Rust 从节点回包接手读取的数据处理。源码复用冻结树 670551a2 的读引擎，已推送的 efficiency-rust 提交 90ffb4bf 用于参考和性能对照。

同一签名驱动下，飞书 635 节点主窗全量读取的 SDK P90 从 2,042 降到 1,003 ms，系统 AX P90 为 405 和 401 ms。用同一份固定回包时，SDK 读取中位数从 1,212 降到 320 ms。腾讯会议中，已有 Rust 读取的冻结版和整体 Rust 版各跑四轮相同的草稿操作，整链中位数为 6.63 和 6.81 秒，扣除主题写入为 6.11 和 6.09 秒。前一组量化了批量读取处理的收益，后一组显示当前样本中其余 SDK 迁移的增量很小。 飞书读取与固定回包 · 腾讯会议读写链

原件 `cua-docs:sdk-rust-read-only-plan-20261112.zh-CN.md`。 内容摘要 `41cd6059c48eb70b`。

[同月目录](INDEX.md)

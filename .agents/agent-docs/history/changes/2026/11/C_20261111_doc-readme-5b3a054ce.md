---
topics: ["window-observation", "performance"]
sources: ["cua-docs:evidence/sdk-rust-feishu-live-20261111/README.zh-CN.md"]
---

# 飞书主窗实际 AX 性能对照

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

对照冻结 SDK 670551a2… 与合并候选 7c65505e…。使用同一签名 macOS 驱动、同一叶 AX 探针和已运行的飞书。SDK 和原样 MCP 分别以 A/B/B/A 开独立会话，每块前两次记录为预热，其中首次读保留在摘要，另取五次稳定样本。每臂每入口 10 次稳定读取均采得 221 节点，MCP 每次 15 条命令。读取使用 view=tree 及 full，不包含输入、写入或图片。

首次 MCP 启动校验发现固定脚本目录与基线启动目录不符，该次没有产生计时样本。修正启动目录后，仍用完全相同的探针脚本，分别校验各臂实际的 SDK 和驱动来源。开始和结束未观察到 Cargo、rustc、Swift 或 QEMU 进程。实机仍会受系统调度和 App 状态影响。

原件 `cua-docs:evidence/sdk-rust-feishu-live-20261111/README.zh-CN.md`。 内容摘要 `fc1fb0dafa1296e6`。

[同月目录](INDEX.md)

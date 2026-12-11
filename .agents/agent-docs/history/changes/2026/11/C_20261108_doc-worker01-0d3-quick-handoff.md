---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-008/attempt-001/control/worker01-operator/worker01-0d3-quick-handoff.zh-CN.md"]
---

# D13-008 · Worker01 快速交接

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

现有宿主准备已核对原始 21 字节 settings（磁盘值 2）和 47 字节 README。当前签名部署是 SDK 0d3b6d6e67fbe5437441b03bdf51ba18c168fe73、原生 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75。基础配置禁用全局输入。Worker01 已完成三文件预置与独立回读，尚未启动应用或建立双窗初态。正式排他移交后，直接从磁盘 before 复验开始。 冻结初态与历史对照 · 文件预置回执 · 签名部署 · 基础配置

launch-a 复用已实证的 LaunchServices open -n、短私有 profile 及文件夹与文件参数。launch-b 使用同一私有 profile 的 Code CLI，打开工作区外的单目录 descriptor。descriptor 只是区分两个窗口，真正被编辑的仍是同一绝对 .vscode/settings.json。CLI 结果须有一个主 PID、两个独立 CG。若 CLI 返回 A 或新开第二个主进程，停在当前状态，先按实际所有权恢复，再在已证明的私有实例用 New Window／Add Folder to Workspace 建立 B。 启动器 · 相同机器实际私有启动 · Code CLI 隔离选项

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-008/attempt-001/control/worker01-operator/worker01-0d3-quick-handoff.zh-CN.md`。 内容摘要 `6cbd719083656293`。

[同月目录](INDEX.md)

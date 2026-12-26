---
topics: ["project-evolution"]
sources: ["cua-docs:sdk-rust-migration-progress-20261110.zh-CN.md"]
---

# Computer Use SDK Rust 迁移实施记录

研发或验收记录。日期 2026-11-10 采用来源标明的日期。

2026-11-11 01:14（北京时间）复查确认桌面未锁定。目标运行时使用临时的 macOS 电源断言保持用户活跃、阻止显示器和系统空闲睡眠，无须修改系统设置。当前 caffeinate 由登录会话中的 local.computer-use.sdk-rust-goal-awake-24h 服务持有；预计 11 月 11 日 19:50 到期。目标仍在运行时提前续期，暂停或结束后释放。

当前完成条件包含功能等价和性能。优先用已通过功能对照的固定快照测出公共执行链路退化，再在最终候选上用相同驱动、诊断配置和实际操作范围验收端到端、首次交付、纯 AX 和非 AX 时延。固定回包上的测量记录公共层开销，实际 AX 采集和平台端到端验收另测。

## 机制与选择

2026-11-10。工作树为 efficiency-rust。实施范围、等价要求和最终切换条件以迁移方案为准。 迁移方案

普通快照的模态与控件组合、压缩编辑、空间规划和非几何布局仍有 Python 实现。branch_prepare 和 branch_render 从 Rust 调用这些阶段。将现有纯 Rust 路线用于普通快照前，还需对齐源引用、部分读取和失败后的回包。 准备调用 · 渲染调用

## 验证及边界

验证机恢复 SSH，9b428504… 的 Windows CP312、CP313、CP314 和 CP315 在独立环境完成离线安装。四个版本均加载匹配的 Rust 扩展，核验官方解释器和冻结 C# 驱动指纹，通过公开 Computer() 构造和关闭。发行矩阵的 11 个目标安装均通过。性能验收暂缓。 Windows 安装记录 · 发行矩阵

9b428504… 已加载。Rust 执行公开句柄和控制器构造判断、原生写入单元、写入与写后观察租约，以及管线的分支契约和运行环境。Python 3,162 项、Rust 197 项通过，CP311／CP312 深树 68 组一致。macOS ARM64 原样 Agent、Intel Rosetta 签名驱动握手、Linux ARM64／x64 GTK 真读写均通过。Windows x64 CP311 在目标机完成干净安装和 WinForms 真读写，冻结版与候选版在实机轨迹上各完整匹配 SDK／MCP 的 80 条驱动请求。CP313–315 深树 108 组也通过。

原件 `cua-docs:sdk-rust-migration-progress-20261110.zh-CN.md`。 内容摘要 `a39429ed41cae15b`。

[同月目录](INDEX.md)

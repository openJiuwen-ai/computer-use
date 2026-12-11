---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/observation-click-research-20261029.zh-CN.md", "document-revision:5c949a9d901d840f8c98d2a5fc6bcc1a28ff039c"]
---

# 观察与点击的三项机制实验

研发或验收记录。日期 2026-10-29 采用来源标明的日期。

日期：2026-10-29。基线为 1b34bb788aaa52e96a90be8444e19b85a7b94cb0，对照资料为 openJiuwen agent-core PR #2130／GitCode !3338 的 dd9e876610f73c1d49d8772da11f7fe6bdaf3f7b。按 computer-use-evolution 分别研究返回超时后的局部效果确认、最终观察稳定采样和未派发失败后的观察反馈。

协调者负责实验与证据审阅；GPT-6.1 Sol 在独立工作区研究和修复；独立 GPT-6.1 Terra 准备者只用 Codex cua_repl 建立初态及清理，项目执行者只经本项目 MCP 操作。各桌面阶段使用数据集统一租约串行交接。本轮使用隔离 AppKit 探针验证机制。

## 验证及边界

46 项 Python 回归通过：MCP 4、点击管线及合同 41、写入管线 parity 1。

NativeClick、NativeActionAdmission、NativeKeyboardTransportPolicy 三组原生机制通过；最终修改后重跑 NativeClick 及 17 项原生架构检查通过。公共架构、目标 Python 文件 Ruff、Skill 生成一致性、diff 检查通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/observation-click-research-20261029.zh-CN.md`。 版本 `5c949a9d901d840f8c98d2a5fc6bcc1a28ff039c`。 内容摘要 `b76343d0c49f4e70`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5c949a9d901d840f8c98d2a5fc6bcc1a28ff039c/docs/archive/acceptance/2026-10/control/observation-click-research-20261029.zh-CN.md)

[同月目录](INDEX.md)

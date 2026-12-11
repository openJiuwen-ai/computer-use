---
topics: ["agent-integration"]
sources: ["cua-docs:agent-desktop-code-comparison-20261105.zh-CN.md"]
---

# agent-desktop 源码对照与可借鉴设计

设计或调查。日期 2026-11-05 采用来源标明的日期。

对方源码固定在 b43ac4f6e892ef608f8851428613c4009f0e84c7，提交说明为 perf(macos): read the app process inventory with libproc instead of spawning ps (#573)。本地只读副本在 [本机路径]。本项目为 5142b3d 加当前未提交改动，包括已删除默认统一 2000ms 截止的修改。

重点阅读了 core 的 ref、actionability、等待、动作回执、观察与坐标入口，macOS 的 AX 采集、动作链、物理输入、焦点、菜单与身份恢复，以及 MCP、batch 和部分 Windows/Linux 截图实现。它自己的实验记录仅作为上游报告，不当成本机验证结果。

## 机制与选择

本次没有启动实现；以下供后续讨论和执行。围绕当前代码增量推进，不把已做好的能力推倒重建。

系统文件面板：沿搜索框原生身份核对宿主、AX 目标、焦点和实际事件 endpoint；同一目标比较元素路线、定向路线与人手基准。

## 验证及边界

为高频路线补充证据账本，记录能成功的准备、拒绝的具体目的和撤除条件。

拒绝应明确属于哪个候选及阶段；单候选失败后评估其他合法候选，不能直接宣布整个意图不可执行。

原件 `cua-docs:agent-desktop-code-comparison-20261105.zh-CN.md`。 内容摘要 `a1e278268eda6785`。

[同月目录](INDEX.md)

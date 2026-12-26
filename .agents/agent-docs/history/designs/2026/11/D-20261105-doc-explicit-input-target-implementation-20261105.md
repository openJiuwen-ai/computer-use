---
topics: ["input-routing", "verification"]
sources: ["cua-docs:macos-explicit-input-target-implementation-20261105.zh-CN.md"]
---

# [macOS] macOS 显式全局输入与 Target：设计、实现及验收

设计或调查。日期 2026-11-05 采用来源标明的日期。

2026-11-05。实施工作树：[本机路径]；分支 codex/explicit-global-input；基线 5142b3d；实现提交 7a05ce1。本文记录 CU-004 的本次已接受增量，不声明 CU-004 全部管理机制或整体 GA 已完成。

同日合并后的需求更新： 用户进一步明确 Computer 全局输入应直接遵循人手输入语义，不保留多余对象检查与分发。本文如实记录 7a05ce1 已实现和已验证的状态；其中“Computer 带目标继续复用 AX／焦点／编辑器准备”、桌面旧接收者及命中保护不是后续必须保留的合同。当前源代码仍有这些门槛，后续按更新后的坐标输入提案 §2.1、§5.3、§6 修改。入口边界、不可变定位值、事件配方、拖拽修复及既有验证证据保留；本次新语义尚未实现，不能用下文验收记录证明已经完成。

## 机制与选择

Computer 直接输入构造不可变 Intent.global_input=True；普通对象请求默认为 False。目标绑定与输入渠道分别携带，不临时切换会话开关。

Target 转成现有 ActOnElement、UIKeyboard、UIPointer 或桌面 ExecuteAction。目标解析、准备、有界恢复、回执与写后观察仍在原主干执行。

## 验证及边界

本轮最终原生驱动 SHA-256：2419b83936a2ed77d75202fceaff36e7341b864e3e4ebc49018bb19718c838df，来自本工作树的 .build/ComputerUseDriver.app/Contents/MacOS/computer-use-driver；SDK 为本工作树的 editable computer_use_engine。基线提交与测试时源码清单保存在 AppKit 工件的 report.json 和 source-manifest.json。

真实腾讯会议链的第一轮工件：.artifacts/explicit-global-input-20261105/。SDK 与驱动均来自本工作树，报告记录驱动 SHA、每次公开调用、输入活动和返回观察。会议未提交。

原件 `cua-docs:macos-explicit-input-target-implementation-20261105.zh-CN.md`。 内容摘要 `6868673a073371f6`。

[同月目录](INDEX.md)

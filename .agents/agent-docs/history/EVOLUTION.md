# 按阶段阅读项目演进

以下事件串联两代实现。每个入口可以继续查阅该次改动、所涉提交和当时的验证范围。

## 2026 年 9 月 · 直接前身

首个提交已经把 SDK、macOS 后端、MCP 与 ReAct 示例放在一起。随后的开发围绕会话、可见窗口、输入事实和多平台能力逐步扩展。 [69e064292539](features/2026/09/F_20260911_1155_cua-programmatic-toolkit-69e064292539.md)

## 10 月 · 从问题发现到公共 SDK

公共仓引入 Python SDK 和 MCP，随后把控制请求收敛到共用管线，提供参考 Agent 和交互式 CLI。早期组件在前身仓的实机问题仍按原版本保留。 [!1](features/2026/10/F_20261026_1625_public-pr-1.md) · [!4](changes/2026/10/C_20261027_1729_public-pr-4.md) · [!7](features/2026/10/F_20261030_1145_public-pr-7.md) · [!8](changes/2026/10/C_20261029_1938_public-pr-8.md) · [!9](changes/2026/10/C_20261030_1023_public-pr-9.md)

## 11 月上旬 · 选路与可验证执行

程序准入与任务结果证据、多路径选择、桌面驱动构建及工作区运行进入公共开发。定位一项失败时需要区分选路、效果确认和宿主交付。 [!12](features/2026/11/F_20261104_1316_public-pr-12.md) · [!15](features/2026/11/F_20261109_1806_public-pr-15.md) · [!16](features/2026/11/F_20261110_1008_public-pr-16.md) · [!17](bugfix/2026/11/B_20261110_1007_public-pr-17.md) · [!18](features/2026/11/F_20261112_1146_public-pr-18.md)

## 11 月中旬 · 观察与平台运行

无障碍阅读处理迁入 Rust。Windows 的前台输入和观察、macOS 的权限准备以及源码 wheel 的构建与加载都有独立改动。 [!21](bugfix/2026/11/B_20261112_1508_public-pr-21.md) · [!22](bugfix/2026/11/B_20261112_1113_public-pr-22.md) · [!23](features/2026/11/F_20261113_1422_public-pr-23.md) · [!32](features/2026/11/F_20261117_2028_public-pr-32.md) · [!33](features/2026/11/F_20261117_2241_public-pr-33.md) · [!35](bugfix/2026/11/B_20261118_1751_public-pr-35.md) · [!40](bugfix/2026/11/B_20261125_1033_public-pr-40.md)

## 12 月初 · 定向后台与调用回执

共用层明确目标解析、派发与 Agent 回执；macOS 机制按实际接收者投递并处理前台归还。Windows 与 Linux 的实现和验收另有相应改动。 [!47](features/2026/12/F_20261201_1606_public-pr-47.md) · [!48](features/2026/12/F_20261201_1952_public-pr-48.md) · [!49](features/2026/12/F_20261201_1617_public-pr-49.md)

## 12 月初 · 预览、压缩与验证成本

MCP Apps 的画中画、无障碍压缩与差量、分段拖动及全量回归分别演进。核心 UT 与需要真实桌面的验证覆盖不同事实。 [!50](features/2026/12/F_20261201_2139_public-pr-50.md) · [!51](bugfix/2026/12/B_20261202_1659_public-pr-51.md) · [!53](features/2026/12/F_20261202_1531_public-pr-53.md) · [!54](changes/2026/12/C_20261202_1753_public-pr-54.md) · [!67](changes/2026/12/C_20261204_1757_public-pr-67.md)

## 12 月 · 跨平台分化及后续候选

Windows 独立桌面、拖动反馈和应用句柄复用有已合入记录。路由输出与 Linux 已选页面误拒在独立修复中处理。macOS 窗口绑定、Decisions 和可复用经验按对应 PR 状态查阅。 [!59](features/2026/12/F_20261204_1048_public-pr-59.md) · [!70](features/2026/12/F_20261209_1502_public-pr-70.md) · [!71](features/2026/12/F_20261207_1958_public-pr-71.md) · [!77](bugfix/2026/12/B_20261209_1121_public-pr-77.md) · [!81](bugfix/2026/12/B_20261209_1043_public-pr-81.md) · [!58](features/2026/12/F_20261202_1756_public-pr-58.md) · [!72](features/2026/12/F_20261207_2025_public-pr-72.md)

## 12 月 · 开发经验与证据检索

开发准则、源码职责和验证入口进入现行手册。历史按事件保存，后续把常见故障的对照方法整理到定位页，并从原问题号直接链接调查和修订。[首次编目](changes/2026/12/C_20261209_1543_project-guide-history-backfill.md) · [目录维护](changes/2026/12/C_20261209_1723_markdown-history-navigation.md) · [故障定位与关联证据](changes/2026/12/C_20261214_agent-troubleshooting-and-history-navigation.md)

## 从一次症状追到修复

日历的日期字段已被点击展开，后续观察又将其收起。原问题和修复分别保存首次能确认的现象及后来取得的机制证据。[原始问题](issues/2026/12/I_20261208_0125_date-fields-collapse.md) · [修复和相邻回归](bugfix/2026/12/B_20261209_1031_selection-range-observation.md)

[完整时间目录](indexes/time/INDEX.md) · [来源覆盖](COVERAGE.md) · [返回档案](INDEX.md)

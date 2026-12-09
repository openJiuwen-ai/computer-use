---
topics: ["foreground", "window-observation"]
sources: ["cua-docs:macos-foreground-continuity-implementation-20261103.zh-CN.md"]
---

# [macOS] macOS 前台准备与菜单连续性实施记录

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

2026-11-04 补充：最新 DeepAgent 实际运行暴露了新窗口 AX 漏采、已交付图片映射回退、窗口引用发布与生命周期矛盾、归还后内部接收状态丢失及离屏准备后无法继续等缺口。下述“完成”仅表示当时记录的实现与特定验收场景通过，不能解释为四类问题已全面解决。具体证据、对本次验收范围的修正及后续整改见11 月 4 日复盘与整改提案。

状态：本轮 macOS 四项机制修复已完成，已验证并合回原分支 develop，最终任务提交 5ec8a4c。Windows/Linux 对应实现与实机验收列为后续；这不代表整个项目已达到 GA。依据已接受提案。本记录持续更新，未通过的项目不计完成。

## 验证及边界

原目录 [本机路径] 已切回 develop，fast-forward 合入 codex/macos-foreground-integration，HEAD 5ec8a4cad6d4a3ee7b353829eb82b8809e146a52。包含期间原分支新增的稳定引用修复，没有回退它们；未推送远端。

在改动原工作区前保存完整补丁、逐文件原件与 SHA；只暂时处理阻止切分支的 38 个已备份路径和 7 个将纳入提交的新增文件。合回后恢复 114 条未提交 overlay，1703 个源码路径与最终组合验收工作区逐一一致，index 无暂存改动。证据 final-merge-backup/{plan,result}.json；其他任务的读取／搜索／MCP 修改仍保持未提交。

原件 `cua-docs:macos-foreground-continuity-implementation-20261103.zh-CN.md`。 内容摘要 `53468be1232dab15`。

[同月目录](INDEX.md)

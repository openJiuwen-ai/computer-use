---
topics: ["project-evolution"]
sources: ["cua-docs:project-issue-retrospective-20261126.zh-CN.md"]
---

# Computer Use 项目历史问题与修复复盘

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

2026 年 11 月 26 日 · 当前检出 codex/macos-permission-onboarding，HEAD fcd294b9

第一优先是连续验证一次公开操作究竟改到了哪里、改了几次。 WPS 的截图点落在 B2，后续文字却覆盖了 A1。Windows 日历已经被发现，读取它却让弹窗消失。Linux 目标应用还没取走粘贴内容，剪贴板管理器先读一次就触发了恢复。三个故障分别发生在首次点击、只读准备和清理阶段，却有共同原因：上一阶段用来决定“可以继续”的信号，无法证明下一阶段真正需要的事实。WPS 原调用与两份复验 · Windows 日历 · Linux 剪贴板

## 验证及边界

本轮在当前工作树运行 52 项定点测试，全部通过。36 项覆盖写回执、部分或未知派发、清理与退休、读取交付、证据发布和启动器失败/取消；另 16 项覆盖三平台格式的读取回包及 Agent 对未知效果的验证和计量。运行使用本仓虚拟环境中的 Python 3.11.16（arm64），SDK 从当前工作树导入，所用 Rust 读扩展 SHA-256 为 84cd38748b6ab24863f19a10c9fbb92c3db034553b2371f61ad2a7ec311e98db。这些是定点的软件回归，历史 GUI 实效以各案注明的版本为准。

原件 `cua-docs:project-issue-retrospective-20261126.zh-CN.md`。 内容摘要 `d46861d1872f4823`。

[同月目录](INDEX.md)

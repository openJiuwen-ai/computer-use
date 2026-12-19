---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/local-broad-a-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 本机广泛 GA 探索：A 批次 01（2026-10-22）

研发或验收记录。日期 2026-10-22 采用来源文件或批次日期。

本轮只测试与记录，未修复生产实现。真实应用覆盖 TextEdit、Finder、App Store、腾讯会议和 Calculator，执行 45 次项目公开写操作尝试，另有文本分页、失效引用及观察检查。40 次返回派发回执、5 次拒绝；其中腾讯会议首次预约入口点击虽返回派发，实际未触发。回执数量不是成功数量，也不以最终恢复覆盖原失败。

本批不足以证明 GA。主要待调查项是 Finder App 快捷键及菜单接收者准备、腾讯会议首次坐标点击无效果与显式 focus、已安装经验目录与 Python MCP 的入口格式不兼容。保存面板重复树是观察质量候选。未发现错目标输入；不存在发送消息、提交预约、改用户文档或删除用户数据的操作。

## 验证及边界

被测：已安装 mcp_computer_use_toolkit_computer_use，Python worker 79133、直属 driver 79152；module=[本机路径]。全批运行 shared、COMPUTER_USE_FOREGROUND_ASSIST=1、COMPUTER_USE_DEMO_FOREGROUND=0。

独立对照：mcp_cua_repl.js，本机 Codex Computer Use。Codex 首次 TextEdit 观察在项目首次写入前；之后逐操作交错采样。macOS Codex 没有对应公开的指定 Element typeText 或 pressKey，这些操作的匹配证据不能由 App 按键替代。

原件涉及 环境和版本边界、操作账本、问题候选与现有问题关联、A-01：Finder正常窗口的 App 快捷键和菜单接收者准备失败（P1候选）、A-02：腾讯会议预约入口首次坐标派发无效果，确认前台后的独立点击能打开（P2／场景补证）、A-03：腾讯会议已交付 text-input 的 focus() 仍以 direct native focus 不支持而结束（P2候选）。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/local-broad-a-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `040f10aefe1cd5b4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/release/local-broad-a-20261022.zh-CN.md)

[同月目录](INDEX.md)

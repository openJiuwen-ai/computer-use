---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/research/control/vscode-quick-open-background-diagnosis.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# VS Code Quick Open 后台输入对照（2026-09-28）

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

本次任务失败的直接原因是：配置启用了前台辅助，后端在每次键盘操作前主动激活 VS Code，旧实现又在操作后自动切回之前的应用。Quick Open 因失焦关闭，跨调用的“打开 → 输入 → 回车”被中断。

这不是 VS Code 无法后台输入，也不是必须新增 set_value 才能完成。同机实测中，本项目在关闭前台辅助时，已有 pressKey → Element.typeText → pressKey 能在后台打开指定文件；移除自动切回之前的构建也具备该能力。

## 机制与选择

原 ReAct 会话配置明确包含 COMPUTER_USE_FOREGROUND_ASSIST=1。它在 16:29:34 的 Command+P 回执中报告 Temporary foreground used; original foreground restored，之后观察不到快速打开输入框。16:30:54 通过标题栏打开面板后的输入回执确认文字已写入，但同一次请求再次恢复前台，随后面板又消失。

Driver 在开启前台辅助时，为输入请求建立 ForegroundAssist。

## 验证及边界

私有原始材料保存在 .artifacts/vscode-quickopen-20260928/，不随仓库发布：

original-turn.json：原失败会话的操作与关键回执。

原件 `cua-programmatic-toolkit:docs/research/control/vscode-quick-open-background-diagnosis.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `24ae11701cb44816`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/control/vscode-quick-open-background-diagnosis.zh-CN.md)

[同月目录](INDEX.md)

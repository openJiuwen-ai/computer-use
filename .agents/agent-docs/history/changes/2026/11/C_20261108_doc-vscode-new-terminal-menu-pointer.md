---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-006/attempt-002/evidence/vscode-new-terminal-menu-pointer.zh-CN.md"]
---

# D13-006 第二轮的 New Terminal 菜单派发

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮自有 VS Code 为 PID 44194、CG 10106，原版本为 515904f6048b92b75176a42bf9c54b0cedc52bc5，全局输入禁用。原有 Code PID 425、CG 105 另列保护。以下 eN 为 MCP execution ID。 模型工具日志 · 独立窗口归属

e3 对自有 Window 0 读取 menu_path=['Terminal']，公开编号 413 为 New Terminal，菜单同时报告 Ctrl+Shift+反引号 快捷键。

## 验证及边界

这次先保留菜单 click 语义。只有确切菜单声明且已匹配当前窗口的快捷键可以作为模型显式使用的恢复路线。此前 Electron 的鼠标菜单与键盘回调可不同，单凭有快捷键不能让 SDK 自动用它替代鼠标 click。任何不移动用户鼠标的新增菜单路线都需要真实对照，同一自有窗口、同一启用的菜单叶、同一可见结果，并对相邻叶和快捷键冲突做负对照。与第一轮 xterm 输入框的 Web Unicode 分类及其实际显式粘贴路径分开跟踪。

本记录与候选只使用宿主归档和隔离源码，无实机输入。原任务整体结果与作用域由独立审核。

原件涉及 模型实际收到的内容、源码可区分的三层、本轮原生回执与输出候选、独立的终端粘贴异常、后续验证范围。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-006/attempt-002/evidence/vscode-new-terminal-menu-pointer.zh-CN.md`。 内容摘要 `022a91042f8307de`。

[同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-003-vscode-command-palette-text-route.zh-CN.md"]
---

# D13-003 VS Code 命令面板键入拒绝

原始问题快照 `D13-003-vscode-command-palette-text-route.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

fe0b1b00bbd3cc1e98cea476b27305f780d5f918 的实机执行 5 在自有 Code PID 55515 / CG 3900 中，用请求 30 定向派发 Cmd+Shift+P，配对释放完成，前台未变。命令面板已经进入请求 36 的原生树。随后的 App.type_text('Git: Create Branch', window=0) 在请求 51 只得到不可用的 key_sequence 候选，公开错误为 Effect: none，没有对应输入 execute。执行 6 使用显式 Computer.type_text 和 Return 后确实到达创建分支的引用列表。

请求 36 的第 143 行记录，公开 #437 对应原生 t450，角色 AXTextField，命令输入提示，AXValue='>'、AXHasPopup=true、AXFocused=false。公开 #441 对应 t438，角色 AXStaticText，值为 Accounts: Manage Accounts，AXSelected=true、AXFocused=true，经 t437 归属 t436 AXList。两者均在原 t1 AXWindow 内，命令面板祖先包含 t9 AXWebArea。


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-003-vscode-command-palette-text-route.zh-CN.md`。

[同月目录](INDEX.md)

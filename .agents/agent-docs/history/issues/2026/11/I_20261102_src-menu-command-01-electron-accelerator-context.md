---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-MENU-COMMAND-01-electron-accelerator-context.md"]
---

# [macOS] MACOS-MENU-COMMAND-01：Electron 菜单原生动作被按快捷键上下文消费

原始问题快照 `MACOS-MENU-COMMAND-01-electron-accelerator-context`。日期 2026-11-02 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修复并实机验证，合入当前分支 51cd20a2。范围为 WRITE-TIER-APP-03 的前台命令语义子缺陷；后台菜单生命周期仍待解决。

模型准确指定 Code 的 File → New Text File，原生 AXPress 后没有文本编辑器、出现 New chat；独立新窗口的可见菜单鼠标正控打开 Untitled-1。已定位 Electron 43.7.7 与 Code 1.143.1 对当前事件来源、快捷键上下文的解释差异，未将其称为已证错误 AX 目标或错误窗口。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-MENU-COMMAND-01-electron-accelerator-context.md`。

[同月目录](INDEX.md)

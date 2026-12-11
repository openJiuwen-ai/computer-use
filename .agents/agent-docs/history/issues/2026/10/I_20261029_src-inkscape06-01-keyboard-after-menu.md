---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/INKSCAPE06-01-keyboard-after-menu.md"]
---

# INKSCAPE06-01: Inkscape 后续 App 快捷键派发后效果未见

原始问题快照 `INKSCAPE06-01-keyboard-after-menu`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

本轮使用修复侧独占实例 computer-use-macos-worker-02，通过本项目 MCP/SDK，加载原冻结驱动 ecc378e9d7acd149c322f6a281617cf590fbb48f80ee5a8cbd53db7533489df5，exclusive，Inkscape 1.4.4。未改源码、未部署候选、没有修复提交，原失败保持。本轮复验并非原宿主内存现场恢复。

三条受控链的菜单后 app.pressKey("super+a") 均在首次请求后选中两对象：前台 Circle（mcp-017..020）、后台 Circle（mcp-023..026）、关闭额外输入诊断并使用封存原始两 Path 种子（mcp-033..037）。每条链均保留按键前的无选中截图与按键后的选中截图；没有效果未知重放或补救。第三条中的历史未确认 super+z 本次实际撤销 Union，与原现场不同；随后经 Redo/原生 Undo 菜单建立无选中状态再检验 ⌘A。此新结果不反推原 ⌘Z 配置已确认，也不消除原 ⌘A 首效失败。


来源 `cua_issues:historical/source-records/cua-dataset/INKSCAPE06-01-keyboard-after-menu.md`。

[同月目录](INDEX.md)

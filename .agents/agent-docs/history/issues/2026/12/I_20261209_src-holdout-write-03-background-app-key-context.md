---
topics: ["target-binding", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT-WRITE-03-background-app-key-context.md"]
---

# HOLDOUT-WRITE-03: 固定后台App根窗口的首次快捷键在公共接收者选择前被挡住

原始问题快照 `HOLDOUT-WRITE-03-background-app-key-context`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

模式为exclusive，运行包 macos-numbers-app-handoff-candidate-20261028；driver SHA256 713c42a2353e5d07de617761aff89f41fa929939a4722f4f915da6bfbd250470。A保存值4后，B仍显示值3且dirty；模型调用既有B句柄 await b.pressKey('super+s')。首次调用被拒绝：

没有发出请求的保存输入。同一Python代码块随后的 await b.read(view='both') 未执行。之后模型用B图像坐标点击编辑器，再调用同一个B App句柄的相同快捷键，进入原生write路线，B保存干净3。这是额外聚焦补救后的效果，不能算首次快捷键成功，也不能据此认定最初原生后台准备一定可成功。


## 定位或复核

状态更新：已验证解决（本例）。新fixed-root候选在A前台clean4/B后台dirty3时，未先点击/聚焦B，直接一次B.pressKey(super+s)已派发；后B成为输入窗口且clean3，A同步3。根独立核对原MCP前后状态、磁盘JSON和README哈希。native两次尝试（一次none、一次process确认派发），全局键鼠序列0，无输入重放。

listApps实际返回App 16为 Code — settings.json — demo-sync，App 17为 Code — settings.json — Untitled (Workspace)。执行上下文保存了 a=computer.app(16)、b=computer.app(17)；B文档路径的捕获事实与A指向同一个本批次demo-sync/.vscode/settings.json。没有发现模型把a/b句柄绑反或选错实例。


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT-WRITE-03-background-app-key-context.md`。

[同月目录](INDEX.md)

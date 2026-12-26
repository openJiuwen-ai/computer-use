---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/settings-lifetime/README.zh-CN.md"]
---

# R200-P003 · 应用退出后的新名称查询

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

在 Worker02 用真实 stdio MCP 比较原基线 0780473 和候选 28376a4。每次开始时都从客体进程目录确认 System Settings 没有运行，之后只启动、观察和关闭本次自有的系统设置窗口。没有更改设置选项，也没有输入键盘或全局鼠标事件。

基线 b1 · Window 1 / PID 4204。客体进程目录为空，公共应用目录报告已安装、未运行。 · 返回旧 App 对象和同一过期错误，没有启动新进程。 · 旧文字 App 及旧运行数字引用过期。原 Dock 仍可读。

原件 `cua-docs:evidence/replay-200-20261108/settings-lifetime/README.zh-CN.md`。 内容摘要 `d7cfd580a050b22a`。

[同月目录](INDEX.md)

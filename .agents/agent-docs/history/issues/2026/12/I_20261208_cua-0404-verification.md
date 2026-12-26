---
topics: ["window-observation"]
relations:
  verifies: ["I_20261208_0010_cua-0404-d13-025-menu-command-tracking"]
sources: ["cua_issues:issues/CUA-0404/verification.md"]
---

# [macOS] GitHub Desktop 原生 New Branch 菜单追踪在指针不在项目上时终止 · 复验

CUA-0404 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，菜单事件消费依赖实际追踪。原菜单点击确认零命令派发后，使用菜单已显示的 ⇧⌘N 一次打开同一 New Branch 测试对话框。同一原生菜单项可依据当前事件类型执行不同回调，通用替换无法从名称和快捷键声明推导。本轮用独立原生菜单验证了这项不等价，原应用的恢复沿用实机日志。

主要证据 · 对照信息

来源 `cua_issues:issues/CUA-0404/verification.md`。

[复验对象 · \[macOS\] GitHub Desktop 原生 New Branch 菜单追踪在指针不在项目上时终止](I_20261208_0010_cua-0404-d13-025-menu-command-tracking.md) · [同月目录](INDEX.md)

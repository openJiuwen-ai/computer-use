---
topics: ["project-evolution"]
relations:
  follows: ["I_20261207_2219_cua-0394-d12-038-directed-console-shortcut-no-effect"]
sources: ["cua_issues:issues/CUA-0394/issue.md#L42", "cua_issues:issues/CUA-0394/issue.md#L76"]
---

# [macOS] Blender 定向 Shift+F4 回报已派发但编辑区未切为 Console · 调查与处置补记

原卡 `CUA-0394` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为内部编辑区选择。 优先级待证。

两次早期脚本在初始布局没有点选一个具体编辑区，直接向 Blender 原窗口发送 Shift+F4，公开回执只证实键事件已派发。后来走 Scripting 标签并点选控制台取得任务通过。

前后不只改变了编辑区准备，也换了驱动，因而早期日志还不能定位实际收到按键的 Blender 编辑区。本轮在 4.2.23 和同一个保存的颜色模板中，使用通过过原任务的邻接驱动，直接键确实使一个编辑区变为 Console。

原件 `cua_issues:issues/CUA-0394/issue.md#L42`。

## 同一原窗口两个编辑区的快捷键对照

按原卡更新日编目，段落未给出独立日期。

复用原 D12-038 颜色模板和 Blender 4.2.23。App 的键盘目标只有原窗口，Blender 的 Shift+F4 处理应用于本地鼠标编辑区。先点时间线后发同一个键，原时间线进入 Console，VIEW_3D 维持。用同一原窗口点 VIEW_3D 再发一次，刚选中的原编辑区也进入 Console。四个调用前后都保留同一独立系统前台，业务读回来自 Blender 自己的 area.type，且没有动原文件。

该内部编辑区语义具有可控、已验收的恢复。不确定局部上下文时，先在目标编辑区内点击一次，再给同一窗口发送快捷键。早期日志只保留了窗口级回执，未观测早期具体区域，无法把其所有未生效原因外推为同一种。与原窗口内部鼠标错投另由 CUA-0498 跟踪。 Blender 已发行版快捷键绑定 · 窗口内错投 实机证据

原件 `cua_issues:issues/CUA-0394/issue.md#L76`。

[原记录 · \[macOS\] Blender 定向 Shift+F4 回报已派发但编辑区未切为 Console](I_20261207_2219_cua-0394-d12-038-directed-console-shortcut-no-effect.md) · [同月目录](INDEX.md)

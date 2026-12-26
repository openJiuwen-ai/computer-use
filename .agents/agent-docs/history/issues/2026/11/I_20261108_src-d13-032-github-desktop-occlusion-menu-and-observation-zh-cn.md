---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-032-github-desktop-occlusion-menu-and-observation.zh-CN.md"]
---

# D13-032 · GitHub Desktop 的定向右击与菜单恢复

原始问题快照 `D13-032-github-desktop-occlusion-menu-and-observation.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

两次基于 GitHub 窗口截图的定向右击，请求 30、65，应用内点命中为原窗口中的 AXGroup，路线要求屏幕点也落在原窗口。激活和 AXRaise 后，前台与光标未变化，右击均在准备检查停止，清理完成。现有回执没有说明最终屏幕点命中了哪一扇窗。应用截图未呈现上层其它应用的浮窗。随后明确选择的全局右击实际移动了光标并派发。约 22 秒后的桌面图证明同一屏幕点落在 Calendar 浮窗范围内，但全局回执没有接收者，无法证实该次点击确由 Calendar 接收。模型的三项业务结果通过，严格作用范围记为 unknown。原生及模型对齐

复验已有障碍回执候选 e966e05 时，保持同窗语义接收者，使用独立签名自有浮窗在已确认点遮挡，控制组无遮挡。每组只调用一次定向点击，保留最终 WindowServer 命中与公开拒绝事实。继续保留对实际全局输入的单独记录。AX 探测报告了 AXShowMenu，模型未执行 element.open_menu()，这条入口需独立在可重复初态测结果。只有证实是同一原生菜单和目标范围，才把它作为对应菜单意图的恢复路径。


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-032-github-desktop-occlusion-menu-and-observation.zh-CN.md`。

[同月目录](INDEX.md)

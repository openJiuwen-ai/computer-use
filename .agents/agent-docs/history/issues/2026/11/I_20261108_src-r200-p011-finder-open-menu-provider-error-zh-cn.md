---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P011-finder-open-menu-provider-error.zh-CN.md"]
---

# Finder 菜单已打开后的 AX 错误与窗口引用

原始问题快照 `R200-P011-finder-open-menu-provider-error.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D02-005 使用同一个废纸篓文件复跑。Finder AXShowMenu 请求 40 返回 -25204 和未知派发。该调用自己的写后观察同时出现真实视觉菜单和 Put Back 元素，并在原生目录加入父窗口 0 所属的 Window 24。截图显示目标文件名，AX 菜单项 236 仍绑定 Window 0。模型把截图窗口 24 用作 AX 元素作用域，调用在本地被拒绝，没有发出输入。改用 Window 0 后，请求 66 的 AXPress 返回 0，原 inode 被放回原路径，另一条废纸篓记录不变。完整独立记录

这次状态支持“菜单确实已打开”，仍需证明目标归属、新旧菜单差异和新捕获的时间边界才能形成可泛化的回执。图像弹层的窗口引用适用于该截图的坐标；元素的作用域沿用其原生绑定。保持这些引用的身份验证，并检查模型是否同时得到了两种可用目标各自的 scope。当前保留原生错误，禁止按错误码自动重放。此链与 D02-001 中 AXOpen 返回 -25205 的文件导航分别判定。Finder 打开文件夹的另一路问题


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P011-finder-open-menu-provider-error.zh-CN.md`。

[同月目录](INDEX.md)

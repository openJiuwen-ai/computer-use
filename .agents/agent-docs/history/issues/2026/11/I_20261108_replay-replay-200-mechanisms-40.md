---
topics: ["window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#40"]
---

# Finder AXShowMenu 已开菜单却报错以及图与元素的独立作用域

200 项回放的历史复盘。按来源文件或批次日期登记。

AXShowMenu -25204 后菜单实际可用，后续把截图 Window 24 当 AX 元素 Window 0 使用遭拒。

D02-005 使用同一个废纸篓文件复跑。Finder AXShowMenu 请求 40 返回 -25204 和未知派发。该调用自己的写后观察同时出现真实视觉菜单和 Put Back 元素，并在原生目录加入父窗口 0 所属的 Window 24。截图显示目标文件名，AX 菜单项 236 仍绑定 Window 0。模型把截图窗口 24 用作 AX 元素作用域，调用在本地被拒绝，没有发出输入。改用 Window 0 后，请求 66 的 AXPress 返回 0，原 inode 被放回原路径，另一条废纸篓记录不变

候选 37deb74 使用过早目录基线并交付全透明图，未合入。菜单树、捕获与图像有效像素待分别复验。

来源 `cua_issues:historical/replay-200-mechanisms.md#40`。

[同月目录](INDEX.md)

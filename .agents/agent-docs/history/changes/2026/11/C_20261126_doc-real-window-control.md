---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/real-window-control.md"]
---

# 腾讯会议定向点击的实机对照

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

在腾讯会议 3.48.1、macOS 26.6.1 上，将腾讯会议固定在真实前台。保持事件目标、窗口与局部坐标不变，分别控制系统鼠标位置和是否额外向进程发送 mouseMoved。公开 SDK 使用父进程继承权限的开发驱动 c413cb99。主窗和只读列表的窗口层、进程以及 AX 标识均由系统独立读取。逐次数据

主窗“全部会议” (673,115) · 另一显示器，定向点击两次均没有打开。主窗左外 40 pt 亦失败。 · 主窗空白处 (731,352) 或 (333,356)，定向点击均打开新的“全部会议”窗口。指针恰好在按钮上也成功。

原件 `cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/real-window-control.md`。 内容摘要 `2857cb81ae8bd919`。

[同月目录](INDEX.md)

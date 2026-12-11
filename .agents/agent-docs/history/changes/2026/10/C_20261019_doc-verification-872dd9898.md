---
topics: ["foreground", "window-observation", "verification"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261019-C16-exclusive-foreground/verification.md"]
---

# [Windows] C16 Windows 前台恢复验收

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

执行者：同一会话自行验收（已获用户授权）；入口：当前源码的独立 SDK/MCP，新进程，未更新插件或重启 Codex。候选 C16g-exclusive-foreground-recovery-20261019，main 基线 9133f9270670e86e7d4e5df0f69547b68e7c81c8，包含未提交修改；实际驱动 SHA256 6986d7de5ebe4e63ed2d64e7526ff27c8f3dc28437236a38514509f3e1c8cf9a。每组实际模块路径、哈希与驱动进程均已保存。Windows 11 10.0.26200；Outlook 1.2026.1001.200；腾讯会议 [网络地址]。

三组独立的原生最小夹具先验证 Win32 激活拒绝、恢复组件和一次真实粘贴，再结束 SDK、关闭自有窗口。三次实际前台均进入隐藏 GameInputServiceWindow（HWND7343210/PID8368/TID27780）；重新建立执行环境和全新目标，通过公开 SDK 的 App.read → Element.paste → 读取及原生状态评分完成，无直接调用恢复探针，无人工恢复。

## 验证及边界

所有原始失败均保留在本机目录，没有以重试成功覆盖原始记录。初始候选未通过：系统菜单关闭后延迟激活原owner；GameInput进程查询返回5而导致恢复前置退出；准备耗尽软预算返回非法空节点图；切换期间临时空前台被误报桌面丢失。F候选已实际恢复，但UIA SetFocus仍耗时约2秒；G在已确认不可查询的隐藏前台下优先采用受控Shell，避免该等待。

验收器另有：ctypes原型跨盘relpath异常及菜单动画等待不足；reset后复用旧变量；自有fixture状态文件读写竞争；FrozenRecord直接JSON序列化；多轮大树累计超过256KiB后确认动作已经发送；动态主页PNG变化使坐标前置检查停止；错误role checkbox未匹配规范 checkBox。均在观察实际状态后修正，未重放可能已执行的正文或确认动作。第二轮Outlook以只读补验确认丢弃，第三轮拆为小调用。一次shared测试准备未再次产生GameInput而正常回到腾讯会议，保留为未满足条件的对照；第二组才完成真实条件下的shared验收。

原件涉及 失败与验收器修正、范围与限制。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261019-C16-exclusive-foreground/verification.md`。 内容摘要 `ed5ed870e0cceb30`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)

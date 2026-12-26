---
topics: ["input-routing", "window-observation", "agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-agent-pointer-2026-10-14.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# [Windows] Windows 虚拟鼠标实现与验收

研发或验收记录。日期 2026-10-14 采用来源标明的日期。

日期：2026-10-14；基线 a790773；直接在 main 实现。Windows 11，单屏 150% DPI，.NET Framework 4.8；测试使用独立 WinForms 窗口及公开 Python SDK，不连接模型服务，也不操作 Outlook／腾讯会议。

Windows 与 macOS 从同一 assets/agent-pointer/cursor.svg、motion.json 生成路径、配色和动画参数，生成结果同时受检查脚本约束。GDI+ 负责绘制，独立非激活、可穿透的 HWND 负责显示；不增加鼠标／键盘事件、输入重放、聚焦或桌面模式切换。

## 验证及边界

实际验收为单屏 150% DPI；负坐标、混合 DPI 多屏、透明第三方录制覆盖层和 UIA 阻塞回收期间的显示连续性未做严格实机验收。几何来自最近一次已有观察，未观察的控件重排可能使提示位置落后；未知矩形隐藏。GDI+ 小幅阴影是原生近似，不承诺跨平台逐像素一致。并发捕获枚举之后另一个进程首次创建浮层的边界仍未验证。

复跑：先 uv run computer-use-build，再 uv run python tools/archive/v5/acceptance/windows-agent-pointer.py。报告分别记录显示验收与坐标输入结果，运行结束清理自有窗口及连接。宿主设置 COMPUTER_USE_POINTER=0 可关闭；已有 MCP reset 后或新会话才加载新驱动。

原件涉及 实际界面结果、自动检查。

原件 `cua-programmatic-toolkit:docs/research/control/windows-agent-pointer-2026-10-14.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `a8c938c601f5121b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/research/control/windows-agent-pointer-2026-10-14.zh-CN.md)

[同月目录](INDEX.md)

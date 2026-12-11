---
topics: ["input-routing", "agent-integration"]
sources: ["cua-docs:agent-desktop-coordinate-fallback-review-20261105.zh-CN.md"]
---

# agent-desktop 坐标输入路线复核（2026-11-05）

研发或验收记录。日期 2026-11-05 采用来源文件或批次日期。

agent-desktop 的 macOS 裸坐标点击是 全局 HID 鼠标移动、按下、抬起，并非向某个应用或窗口投放定向鼠标事件。它能作为“真实输入兜底路线怎样保持简单”的参考，不能作为“后台定向点击应天然获得与真实鼠标相同焦点”的证据。

它把裸坐标路线与 AX 元素路线分开：裸坐标不要求 AX 角色、动作列表、元素可见性、AX 命中或 AXFocusedUIElement。但应用键盘路线仍依赖 AX 焦点读数，因此也没有完整解决“AX 信息不完整时仍能完成坐标点击后输入”的目标。不能原样搬入其键盘拒绝条件。

## 验证及边界

Windows 使用全局 SendInput，坐标约定是物理像素。crates/windows/src/input/mouse/mouse_coord.rs:1–10,27–33,51–65 明确按主屏或虚拟屏转换到 0–65535，非主屏加 VIRTUALDESK；crates/windows/src/system/runtime/dpi.rs:53–58 使用 PER_MONITOR_AWARE_V2。不能把 macOS point 缩放规则共用到 Windows。

Linux 不能笼统地说“所有 Wayland 指针实现不存在”：确有专用 Shell 的 RemoteDesktop 指针路线。但公共裸坐标入口通过 crates/linux/src/adapter.rs:321–327 在 Wayland 拒绝；crates/linux/src/input/deliver.rs:39–60 普通 mouse_event 也只派发 X11。特殊 Shell 路线不能当作通用 Wayland 坐标兜底已完成的证据。

原件涉及 样本与证据范围、核心结论、macOS 调用链、1. 截图并未提供可直接用于点击的图像坐标绑定、2. 裸坐标点击没有 AX 资格门槛，也没有应用/窗口目标、3. 点击采用完整真实指针事件序列。

原件 `cua-docs:agent-desktop-coordinate-fallback-review-20261105.zh-CN.md`。 内容摘要 `eee784b6369e1fc6`。

[同月目录](INDEX.md)

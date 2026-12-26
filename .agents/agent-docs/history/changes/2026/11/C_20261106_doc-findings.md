---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/multi-window-popup-ga-20261106/codex-menu-execution/static/findings.zh-CN.md"]
---

# 当前 Codex CUA 菜单坐标点击的静态执行路径

研发或验收记录。日期 2026-11-06 采用来源标明的日期。

坐标点击可以在 Controller 层转换成 AXPress，但这里的分流条件是 MouseEventTarget.accessibilityWindow 能转换为 MenuUIElement，不是单独检查命中元素的 AXMenuItem 角色。 当窗口属于该类型、没有长按/实际 held key/修饰键、命中元素存在且其 actions 含 Press 时，Controller 直接调用该元素的 perform(action: .press)；这个分支不会进入 ApplicationUIElement.sendClick。

主调查已对这次普通 NSPopUpButton 的坐标 [300,333] 选择取得正向运行时证据：目标 AppKit 收到 AX perform 请求并进入 -[NSMenuItem accessibilityPerformPress]，随后选中 Beta；已解析的菜单 down/up handler 断点均未命中。这与上述静态语义分支相符，说明本次成功是 坐标定位后执行 Accessibility Press，不能拿它证明“向菜单投放的鼠标 down/up 已正确工作”。尚未直接观测的是 Codex 本体的具体分支寄存器与原始 AX 返回码。

## 机制与选择

日期：2026-11-06。本记录由独立静态分析代理生成，Codex 本体证据限于离线分析；下文另行标明主调查提供、已读回核对的 fixture 运行时证据，不将静态可达路径当作本体断点观测。

运行时原始证据：trace.json，REA Evidence ev_4db4396f2920fe19fd98bedf7151484ecb027cb44ae64815fadc35561bd0326c；fixture 自记日志：events.jsonl。6 个 exact-function 断点全部解析，5 次命中，未触及事件/资源上限：

## 验证及边界

本次目标进程收到 NSMenuItem Accessibility Press、实际 Beta 选择已经确认；Codex 本体 MenuUIElement 分支的寄存器、原始 AX 返回码及额外祖先准备调用没有直接断点证据。已监控的目标方法没有额外菜单项 Press 命中，但祖先路线是否被静态跳过仍属推断。

主调用此前建立的焦点保护/菜单抑制状态；静态分支绕过 sendClick 不等于全进程没有既存保护组件。

原件 `cua-docs:evidence/multi-window-popup-ga-20261106/codex-menu-execution/static/findings.zh-CN.md`。 内容摘要 `3d97bc7bd39788f8`。

[同月目录](INDEX.md)

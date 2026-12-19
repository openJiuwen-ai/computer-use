---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/local-menu-actions-2026-10-13.zh-CN.md@a5cf4d9fa478", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 组合元素右键与局部菜单动作

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

日期：2026-10-13。范围：公共 Python 执行解析与 macOS 原生对象动作；不改模型 API，不按应用名判断。

元素中心的系统命中对象可能是内部布局节点。原实现只接受固定按钮等角色的被动成员；可点击 Group 及仅声明 ShowMenu／ScrollToVisible 的内部 Group 被拒绝。现在允许具有原生主点击动作的布局 owner，并且仅在 macOS 右键、owner 明确支持 AXShowMenu 时，容许路径内布局成员只有 AXShowMenu／AXScrollToVisible。仍发送真实右键鼠标序列，不用 AXShowMenu 偷换右键语义。独立按钮、编辑器、可写／可聚焦成员、其他动作、未知动作目录、冲突父关系仍是边界。Python 的选择依赖包含原生动作与路径，派发前驱动重新检查。

## 机制与选择

所有 AXMenu／AXMenuItem 曾被笼统视为应用菜单命令，导致本可 AXPress 的局部右键菜单没有可选执行路线。现在区分 applicationMenuContext：应用菜单栏路径仍需命令接收窗口准备；局部菜单走普通原生对象动作，不要求虚构菜单栏祖先。

## 验证及边界

独立 AppKit 夹具 tests/fixtures/LocalMenuProbe.swift 定义可点击 Group、内部支持菜单的 Group 及 NSMenu，不包含飞书名称。tools/archive/v5/acceptance/v5-local-menu.py 通过公开 Python API执行元素右键，再点击菜单项；真实回调计数为 rightMouseDown=1、complete=1。前台辅助关闭，前后检查点均为 Codex；这不是连续前台监测。产物：.artifacts/local-menu-20261013-final/。

Swift LocalMenuAttachmentTests 覆盖附着路径、已脱离菜单、不同窗口、嵌套窗口、菜单栏和非菜单目标。Python 测试覆盖内部成员解析、独立动作拒绝、局部菜单 click／显式 action、openMenu 子菜单证据以及原菜单栏路径。

原件 `cua-programmatic-toolkit:docs/research/control/local-menu-actions-2026-10-13.zh-CN.md@a5cf4d9fa478`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `375cacaeef22bd34`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/research/control/local-menu-actions-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)

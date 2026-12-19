---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/cua0024-observed-sheet-scope-fix-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# CUA-0024：父树元素的原观察 sheet 输入范围修复

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

已在不依赖 Preview 名称的 AppKit NSOpenPanel → Go To 场景复现 CUA-0024，并证实父树与模态树发布的是相同 AX sheet、相同 AX 输入框。旧驱动对父树字段报 blocked_by_modal / effect none；候选驱动对同一个仍存活的原字段完成公开 Element.typeText(..., replace=True)，读回完整目标内容。原父窗口字段以及不含 node 的父窗口输入继续被模态阻挡。

修复只改变 macOS 原生输入范围解析：保留原 App 根、原节点、原观察 surface；输入准备可以使用该节点在最初观察中已经记录、当前身份仍有效、且在新鲜窗口目录中确证的更近 sheet。不采用后来新出现的 sheet，不按名称、标识符、矩形或前台状态改绑元素。每次实际输入前的原根存活、模态、归属、最终 owningWindow 检查和不重放规则继续执行。

## 机制与选择

日期：2026-10-23。角色 B 负责根因、定向修复和自有原生夹具；真实 Preview 由角色 A 独立复验。本报告不更新问题卡或总状态。

Apple 官方 SDK AXAttributeConstants.h:573–605 区分了两种关系：AXWindow 返回附着 sheet/drawer 的父 AXWindow；AXTopLevelUIElement 可以返回最近的 window/sheet/drawer。因此字段或 sheet 的 AXWindow 指向父窗本身不是 provider 错误，也不能当成该字段属于父文档正文的证明。AXParent 则表达真实视觉层级的容器关系。Apple AXWindow、AXTopLevelUIElement、AXParent。

## 验证及边界

初始仓库为 main、clean，HEAD 505c4a16c31957ad80dc5b467a0000540ac488e5。系统 macOS 26.6.1 / 25G76，Xcode 27.1 / 27A9275，SDK 27.0。SDK 为当前 editable 源码模块；桌面模式始终 shared，测试进程前台辅助授权为 1、demo 为 0，没有修改全局配置。

对象 · SHA256 · 冻结副本 inode / 对照实际 driver PID

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/cua0024-observed-sheet-scope-fix-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `c8138cdbf4016c3a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/release/cua0024-observed-sheet-scope-fix-20261023.zh-CN.md)

[同月目录](INDEX.md)

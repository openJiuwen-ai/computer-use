---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/nested-view-service-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 嵌套视图服务的元素归属

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-28。本轮新虚拟机首次授权暴露：System Settings 文件选择器的 Go to Folder 字段可读、可写，却在 Element.typeText 入口返回 stale_target，没有派发文字。

## 机制与选择

只读原生探针确认三个不同身份：可见窗口属于主应用；字段的公开 AXUIElementGetPid 返回中间扩展服务；实际 AX 实现又位于该扩展启动的文件面板服务。普通 AppKit 文件面板只有一层转发，不能覆盖这种嵌套关系。认证字段也观察到相同结构，但本轮不把它计为修复后的完整认证验收。

旧逻辑要求字段公开 PID 等于主应用 PID，把有效的嵌套控件误判为已脱离应用。修复保持 Computer → App → Element 接口：

## 验证及边界

普通 AppKit 原生夹具先完成“按钮 → 文件面板 → Go to Folder → 替换路径 → 元素 Return → 选择文件”，实际回调只执行一次、目标路径正确、原文件内容不变。首轮验收脚本错误地要求按钮只有 clickable 一个状态，且干净虚拟机首次编译采样器超过 30 秒；已分别允许附加焦点状态、将操作开始前的编译预算调整为 120 秒。正式脚本复测通过：234 个桌面样本完整覆盖、最大间隔 134 ms，临时前台辅助后桌面首尾恢复。

真实嵌套面板的定向链完成路径替换、Return，界面进入 Documents 后取消；AX 和截图均核对实际目录。面板关闭后再向旧字段输入，在派发前返回 stale_target／effect:none。86 个桌面样本完整覆盖、最大间隔 59 ms，四类桌面状态未采样到变化。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/nested-view-service-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `91c05f597b369273`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/nested-view-service-acceptance.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/app-selection-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 工作窗口选择与原生动作验收

研发或验收记录。日期 2026-09-22 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-22。针对 LibreOffice 打开失败诊断 修改通用 SDK 和 macOS 后端，不按应用名、文档标题或特定快捷键分支。默认桌面模式仍是 shared。

## 机制与选择

一个 App 对应一个固定工作窗口，类比屏幕共享的窗口选择。Computer → App → Element 和公开方法签名不变。

computer.app(name) 只构造句柄，首次 read() 才解析/必要时启动。多个进程或多个独立工作窗口匹配时返回 ambiguous_target 和候选 id，模型通过 computer.app(candidate.id) 选择。

## 验证及边界

本轮验证菜单不受多余键盘校验影响、App 固定工作窗口、同进程输入隔离及上述实际操作链。LibreOffice 的快捷键成功是在原生 Open/Cancel 后验证的；不能据此宣称所有“应用内部响应链未就绪”的后台快捷键状态都已修复。此前“关闭真实键盘窗口后退回默认菜单”的单独状态仍需独立验证，不通过隐式前台激活或将按键偷换成菜单命令来宣称通过。

Windows/Linux 后端未实现。shared 仍不保证所有应用都能在后台建立键盘响应链；不支持时如实报告，不自动切换模式。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/app-selection-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `6c44cfe9ff3dbbdd`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/app-selection-acceptance.zh-CN.md)

[同月目录](INDEX.md)

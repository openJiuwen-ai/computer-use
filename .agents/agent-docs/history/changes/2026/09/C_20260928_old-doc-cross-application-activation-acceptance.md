---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/cross-application-activation-acceptance.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 跨应用激活的归属与反馈（2026-09-27）

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

原生动作可以直接调用系统打开另一应用，原应用自己并没有进入前台。旧恢复范围只检查“工具主动借用前台”或“原目标应用自行激活”，所以直接跨应用激活可能没有任何反馈；另一条经前台准备的路线则把变化称为 externally，错误暗示已经确认由外部触发。

## 机制与选择

Apple 的 NSWorkspace 激活通知公开的是被激活的 NSRunningApplication，没有该通知的触发者或对应 AX 请求标识。因此，仅凭本次请求期间出现另一前台，不能确认它是原生回调、用户操作还是其他程序的结果。后端不应据此擅自抢回焦点，也不应把原因描述为已经确定。

## 验证及边界

自建两个普通 AppKit 应用，Source 的按钮／菜单通过 NSWorkspace 打开 Receiver。不是模拟 API 返回值，实际检查了前台 PID、原生回调计数和旧 App 的窗口绑定。

基线复现：按钮路线实际切到 Receiver，回执没有任何前台说明；需前台准备的菜单路线则报告 externally。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/cross-application-activation-acceptance.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `30915620c6248ed9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/archive/acceptance/cross-application-activation-acceptance.zh-CN.md)

[同月目录](INDEX.md)

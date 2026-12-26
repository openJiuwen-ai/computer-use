---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/context-menu-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 跨调用上下文菜单验收（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

目标：Agent 右击对象后，能够先观察菜单，再执行菜单项；菜单缺少无障碍信息时，仍能通过它自己的窗口截图继续操作。沿用 Computer → App → Element，不要求模型管理前台或选择底层事件策略。

## 机制与选择

旧临时前台辅助在每次请求后恢复用户窗口。右击虽然打开了菜单，但应用随即失活，菜单在模型下一次观察前关闭。另一个问题是鼠标点击菜单被要求先让菜单成为 key window；普通弹出菜单未必能取得键盘焦点，强制激活可能反而关闭它。

宿主显式启用 COMPUTER_USE_FOREGROUND_ASSIST=1 时，后台右击改用已有的窗口定向鼠标事件，并短暂把真实指针放到目标位置。操作后恢复指针，不先激活应用，因此无需跨请求占用用户前台来保留菜单。真实指针用于兼容应用主动读取系统鼠标位置的实现。

## 验证及边界

Swift 构建、TypeScript 类型检查、macOS 原生机制测试、Skill 格式检查通过。临时前台输入回归覆盖文字、粘贴、接收者改变、取消与恢复；严格 shared 的动作语义回归也通过，分别见 .artifacts/foreground-assist-1790446978345/ 和 .artifacts/action-intents-1790447109283/。

这里证明通用 NSMenu 和实际 LibreOffice 菜单的跨调用操作链可用，不等于所有 OSWorld 题目完整通过。非标准窗口层级的自绘菜单、必须依赖真实前台的菜单仍可能受限；不会为此自动延长前台占用或重放动作。没有对所有应用宣称后台点击都能成功。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/context-menu-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `910ffdc6b2e0edc5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/context-menu-acceptance.zh-CN.md)

[同月目录](INDEX.md)

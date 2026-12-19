---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/control-menu-keyboard-acceptance.zh-CN.md", "document-revision:b349263e03b6e96b9bad16c22d2b7ef058239d6a"]
---

# 原生控件菜单的键盘交互（2026-09-27）

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

干净归档 729dfe3 的 ReAct Agent 在 Automator 新建、编辑、保存、运行一个文本工作流程。业务任务最终完成，但保存面板的位置菜单展开后，App.pressKey("Escape") 关闭了整个保存面板。模型随后重新打开保存面板恢复；这不能计为菜单链首次成功。

后端在发送按键前统一准备窗口。已授权的前台辅助激活文档时，AppKit 会先关闭正在跟踪输入的菜单；随后 Escape 就由底层保存面板处理。不是模型选择了错误的按键，也不是 Automator 特有行为。

## 验证及边界

ControlMenuKeyboardProbe.swift 只使用普通 AppKit 控件，记录菜单打开／关闭、真实高亮项、提交值、应用激活及底层取消计数。公开 SDK 测试覆盖：

openMenu → App Escape 不插入 read：只关闭菜单，文档取消计数仍为 0。

原件 `cua-programmatic-toolkit:docs/control-menu-keyboard-acceptance.zh-CN.md`。 版本 `b349263e03b6e96b9bad16c22d2b7ef058239d6a`。 内容摘要 `b922886a57228bf3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/b349263e03b6e96b9bad16c22d2b7ef058239d6a/docs/control-menu-keyboard-acceptance.zh-CN.md)

[同月目录](INDEX.md)

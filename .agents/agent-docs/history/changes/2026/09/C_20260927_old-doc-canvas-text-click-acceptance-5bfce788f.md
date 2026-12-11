---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/canvas-text-click-acceptance.zh-CN.md", "document-revision:57026c25a42a141d0b7ac6dad35dc4180468a52a"]
---

# 文本区点击、字符落点与输入目标验收

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27，在用户授权的 shared + COMPUTER_USE_FOREGROUND_ASSIST=1 下检查 OSWorld 第 6 题的点击错误。修复只依据原生角色、字符几何与焦点，不包含应用名称、标题内容或固定坐标。

## 验证及边界

CanvasTextClickProbe 使用普通 AppKit 应用：画布文本可读，但单击只选择、在字符上双击才允许编辑；另一个输入框先持有焦点。测试检查真实 NSTextView／NSTextField 的内容、原生点击次数、字符命中次数及前台窗口和指针恢复，不以工具未报错为通过。

修改前，单击后 App.typeText("WRONG") 实际写进旧字段，证据 .artifacts/canvas-text-click-1790458179081/。

原件涉及 两个独立原因、原生与真实界面验证。

原件 `cua-programmatic-toolkit:docs/canvas-text-click-acceptance.zh-CN.md`。 版本 `57026c25a42a141d0b7ac6dad35dc4180468a52a`。 内容摘要 `f11ce111a97847fc`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/57026c25a42a141d0b7ac6dad35dc4180468a52a/docs/canvas-text-click-acceptance.zh-CN.md)

[同月目录](INDEX.md)

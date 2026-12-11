---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/replacement-followup-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生替换后的输入上下文（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

普通 AppKit 双窗口中，分别对 Alpha、Beta 文本框调用 typeText(..., {replace:true}) 都写入正确；随后 Alpha.pressKey("Return") 成功，Beta.pressKey("Return") 却在发送前失败。AXMain 的 setter 返回成功，但窗口及焦点报告仍在 Alpha，Beta 没有收到 Return。

原生全文替换只保证请求的文字编辑，不保证键盘焦点。旧实现保存了输入目标的校验证据，却没有将这一目标用于下一次 App 输入的准备。单独增加窗口焦点属性写入无效：普通 AppKit 窗口并没有对应的可写能力。同一失败场景改用已有的 Element.pressKey 即可通过，说明需要复用控件输入准备，而不是不断叠加窗口激活。

## 验证及边界

所有操作走公开 SDK，严格 shared、前台辅助关闭。

原先失败的 Alpha／Beta 替换 → App Return 链通过，实际值及提交接收者分别正确。393 次桌面采样，最大间隔 59 ms，未观察到前台、鼠标、修饰键或剪贴板计数变化。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/replacement-followup-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b3b89600c59eab62`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/replacement-followup-acceptance.zh-CN.md)

[同月目录](INDEX.md)

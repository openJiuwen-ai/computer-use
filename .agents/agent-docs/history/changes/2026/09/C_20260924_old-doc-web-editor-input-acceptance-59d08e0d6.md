---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/web-editor-input-acceptance.zh-CN.md", "document-revision:fcbf5fff6088fb9630b490be6732e4c55ad8a5cc"]
---

# Web 编辑区输入修复与验收

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

2026-09-24，针对 macOS 邮件新建正文无法输入的实际轨迹，修复可编辑 Web 文档识别、内部编辑器解析和键盘接收进程路由，并增加显式纯文本 App.paste(text)、Element.paste(text)。MCP 仍只有一个程序执行工具，没有增加按应用名称分流的实现。

正文可以是 AXWebArea，不一定包含 AXTextArea。此前编辑器解析只接受部分原生文本角色，直接对邮件正文调用 Element.typeText 会在输入前被拒绝。现在要求真实的可写文本证据；普通只读网页不会因此被当成编辑器。

## 验证及边界

创建无收件人的独立草稿 Computer Use input acceptance 20260924，没有发送邮件。先在主题输入框输入标识，再直接调用正文 Element.paste，正文正确出现中文、表情和两行文字；没有要求模型手动点击正文，也没有先用 Codex 设置焦点。随后由本项目 Element.typeText 追加 ASCII，App.paste 再追加中文。

文字子树与人工检查的 PNG 一致，收件人、抄送仍为空，发送按钮禁用。最终一轮 107 个连续桌面样本中，前台应用、鼠标位置及修饰键均保持；剪贴板计数因临时使用增加 2，前后完整内容摘要一致。这组采样不证明采样间不存在瞬变，也不覆盖所有第三方剪贴板并发程序。

原件 `cua-programmatic-toolkit:docs/web-editor-input-acceptance.zh-CN.md`。 版本 `fcbf5fff6088fb9630b490be6732e4c55ad8a5cc`。 内容摘要 `b2d40436867ff7b9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/fcbf5fff6088fb9630b490be6732e4c55ad8a5cc/docs/web-editor-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)

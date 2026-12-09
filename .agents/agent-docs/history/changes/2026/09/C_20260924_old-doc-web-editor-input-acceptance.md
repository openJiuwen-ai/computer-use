---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/web-editor-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Web 编辑区输入修复与验收

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-24，针对 macOS 邮件新建正文无法输入的实际轨迹，修复可编辑 Web 文档识别、内部编辑器解析和键盘接收进程路由，并增加显式纯文本 App.paste(text)、Element.paste(text)。MCP 仍只有一个程序执行工具，没有增加按应用名称分流的实现。

## 验证及边界

创建无收件人的独立草稿 Computer Use input acceptance 20260924，没有发送邮件。先在主题输入框输入标识，再直接调用正文 Element.paste，正文正确出现中文、表情和两行文字；没有要求模型手动点击正文，也没有先用 Codex 设置焦点。随后由本项目 Element.typeText 追加 ASCII，App.paste 再追加中文。

文字子树与人工检查的 PNG 一致，收件人、抄送仍为空，发送按钮禁用。最终一轮 107 个连续桌面样本中，前台应用、鼠标位置及修饰键均保持；剪贴板计数因临时使用增加 2，前后完整内容摘要一致。这组采样不证明采样间不存在瞬变，也不覆盖所有第三方剪贴板并发程序。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/web-editor-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `6646178ef9db7de6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/web-editor-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)

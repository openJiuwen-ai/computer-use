---
topics: ["window-observation", "verification"]
sources: ["cua-docs:window-close-implementation-20261105.zh-CN.md"]
---

# CU-006：指定窗口正常关闭的实现与实机验证

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

2026-11-05。在 D35 所在工作树 [本机路径]、分支 codex/d35-app-window-scope 上增量实现。用户发现屏幕共享标识会占据左上角标题栏，使模型难以找到关闭按钮，要求增加 app.close_window(7)。本轮只实现 macOS；Windows／Linux 保留同一公开方法，但返回能力尚未实现的错误，不转为全局快捷键。已随 D35 提交为 dadf03b，并在整合 develop 新输入能力后通过 7ac41c0 合回原 develop；未推送。以下原始验收版本仍保留为历史证据。

窗口编号使用 SDK 已发布的编号，不能传标题或当前焦点代替。close_window() 是同步方法，一次调用内解析当前技术事实、落实正常关闭请求并返回有界的相关观察。无须先读一整棵树来查找关闭按钮，也不依赖按钮在截图上可见。

## 验证及边界

实际创建两份自有文档，截图 A 后通过新接口关闭 A，B 仍保持原内容并可操作；首次实测得到 window_lifecycle=closed。另外观察到 TextEdit 未命名文档本次直接关闭，没有出现测试脚本预期的确认框，不能用这个应用行为证明 SDK 的确认框处理有问题。确认框义务由上面的真实 AppKit 委托链验证。

后续 TextEdit 验证中，关闭 A 后返回 unknown，脚本原先要求必须为 closed，因此记录为失败，未将其改写成通过。后续目录只剩 B，没有改投 B；自有 B 已用新接口清理。正常关闭入口已可用，但销毁状态的正向确认仍可能不充分。 沿用未知状态，不依据一次窗口缺席宣判销毁，也不据此重复关闭。

原件涉及 已交付接口和语义、实现路径、实机证据、腾讯会议：共享标识覆盖关闭按钮、原生 AppKit：双窗口、拒绝、确认和取消、TextEdit：正常关闭及观察边界。

原件 `cua-docs:window-close-implementation-20261105.zh-CN.md`。 内容摘要 `094d22dffdc2be6f`。

[同月目录](INDEX.md)

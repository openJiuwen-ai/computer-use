---
topics: ["input-routing"]
sources: ["cua-docs:e2e_tasks/compat/04-web-input.md"]
---

# 04 WebKit 输入

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

Backend Comparison Web · 300 秒 · 1 次

用 web_input.swift 构建并启动测试应用。待内嵌 WKWebView 的三个页面均写入 state.json，保存初始状态。该用例使用原生应用的嵌入式视图。

## 验证及边界

pages.body.bodyText 规范化换行并去除边缘空白后为 你好🙂\nsecond line，中间是真实换行。

pages.controls.textarea 为 Textarea 中文🙂，rich 为 Rich 中文🙂，readonly 为 LOCKED。

原件涉及 发给 Agent。

原件 `cua-docs:e2e_tasks/compat/04-web-input.md`。 内容摘要 `6f040627d465a677`。

[同月目录](INDEX.md)

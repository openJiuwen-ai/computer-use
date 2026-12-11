---
topics: ["preview"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/preview-field-editor-20261009.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# PDF 表单字段与内部编辑器修复

研发或验收记录。日期 2026-10-09 采用来源标明的日期。

原始 ReAct 会话为 2026-10-09T09-08-39-911Z-MQlNrw。两次 Preview 操作分别填写 Zenith、Prism 发票。第一份最终成功，但并非第一条输入就成功；两份遇到的是同一种字段／编辑器识别错误。

Zenith，步骤 41 · 对客户字段 typeText({replace:true}) 失败，报告焦点在同名的文本输入区 · 观察节点为文本字段，实际接收者为内部编辑器；控制层没有识别两者关系

## 机制与选择

日期：2026-10-09。范围：macOS 控件输入和点击；公开 API、显式读取、固定窗口及桌面模式约定不变。

## 验证及边界

所有写入都通过本项目公开 SDK，调用相同的 macOS 后端；本轮没有重跑完整的多应用 ReAct 任务。

真实 PDFKit 双窗口：原生程序直接使用 PDFView 和表单注释，不定制 AX 返回值。修改前复现字段／编辑器不匹配；另复现 AXPress 点击后文字落到原字段。修复后两份表单的明确元素替换、点击后 App 输入均通过，其他字段及另一文档保持不变。用例通过真实 PDFDocument 值验证，并保存观察和截图。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/preview-field-editor-20261009.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `9d47e7f781b673fe`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-10/control/preview-field-editor-20261009.zh-CN.md)

[同月目录](INDEX.md)

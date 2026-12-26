---
topics: ["foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/property-replacement-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 不可靠焦点报告下的定点属性替换验收（2026-10-16）

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

范围：macOS 26.6.1（25G76）／Apple Silicon，基线 35a309ab，对应本记录随提交的改动。模型继续使用 Element.typeText(text, {"replace": True})；本次不是全量 GA 通过声明。

WPS 名称框 AXValue 可写、AXFocused 可写、AXSelectedText 不可写；准备后界面可见高亮，但局部 Focused=false，应用只报告父容器。既有键盘路线正确地拒绝未经确认的 Element 接收者；既有独立 Value-only 合同又排除了可聚焦控件，导致没有可用的元素替换路线。此前 Codex setValue 加窗口 Return 已选中正确范围，见同状态对照。

## 机制与选择

Apple Accessibility 模型区分属性写入、动作与通知；可写性并不承诺应用的编辑回调。固定版本 cua-driver 88602d15650af6968e78cfcd912d9f98356a5af6 的 AXValue 写入直接调用属性 setter；其 document_edit 还专门处理 setter 不触发文档 dirty／undo 的情况。这里借鉴定点写入能力，不复制补发空格和退格的副作用探针，也不普遍优先赋值。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/property-replacement-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `2eddb539b4a42425`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/property-replacement-20261016.zh-CN.md)

[同月目录](INDEX.md)

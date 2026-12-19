---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-reading-organization-2026-10-16.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# [Windows] Windows 正文来源与阅读组织：实现与验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

以下是同一份事实分别使用本轮前的归一化和当前归一化回放；历史样本的基线字符数与原研究一致。它不是两个时间点的界面对比。

样本 · 原生节点 · 主树节点，前 → 后 · 主视图字符，前 → 后 · 原生字段逐项记账

## 机制与选择

文档请求正文时，主视图 Document text 和 readText() 一起绑定 Text.DocumentRange 的同次快照。空正文保留为空；失败、未采集、类型异常和截断分别保留，不以另一个字段冒充正文。

Value.Value 与 RangeValue.Value 分别保留为 Control value、Range value。普通输入框继续优先当前 Value；其他来源仍独立展示／记账。只有完整且相同的来源可以共用展示，相同截断预览不视为完整相等。

## 验证及边界

新增 tests/fixtures/WindowsReadingProbe.cs：真实 WPF 富文本控件同时暴露不同的 Text 与 Value，具有匿名布局、Raw-only 文字、普通输入框、独立按钮及开关。自定义范围包装器记录并拒绝选区／滚动／写值调用；窗口独立保存实际正文、选区和滚动状态。

通过 tools/archive/v5/acceptance/windows-reading.py 对实际 SDK／C# 驱动验收。驱动从当前源码隔离构建，避免替换其他正在运行的后端。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-reading-organization-2026-10-16.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `ab582424099e12c4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/research/observation/windows-reading-organization-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)

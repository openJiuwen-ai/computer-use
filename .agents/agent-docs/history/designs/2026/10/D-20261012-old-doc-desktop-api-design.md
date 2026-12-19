---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v0.1/desktop-api-design.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# Desktop API：电脑操作接口设计草案

设计或调查。日期 2026-10-12 采用Git 提交日期。

find() 只构造惰性定位器。执行 click()、fill()、focus()、read() 和 waitFor() 时，才在对应窗口和父级作用域中重新查询。

同一选择器中的字段按 AND 匹配，字符串精确且区分大小写。空选择器和空字段值无效。

## 机制与选择

跨平台适配在驱动层完成：对调用者暴露相同概念，并用能力信息和 UNSUPPORTED 诚实表达差异。

本文件只是规范目标，尚未实现或验证任何平台适配器。

原件 `cua-programmatic-toolkit:docs/archive/designs/v0.1/desktop-api-design.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `68299b60e92378d3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/designs/v0.1/desktop-api-design.zh-CN.md)

[同月目录](INDEX.md)

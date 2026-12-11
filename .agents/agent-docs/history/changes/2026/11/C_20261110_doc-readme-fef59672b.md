---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-portable-semantics-20261110/numbering-preparation/README.zh-CN.md"]
---

# 普通读取的编号与展示准备

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python 基线树为 670551a2f8d2799bdefa641d114563fd3ac493c3。本轮合并验证树为 a85fbd11a714b2d3836a39387d9f749c60733705，CPython 3.11 macOS debug 扩展 SHA256 为 ffc629d917ebb648d1cf03cfcc53db33fe8bcb7af4c1c4cc1291d46cf35dc090。

Rust 持有普通会话的显示编号。预览和编号按每个窗口交错执行，处理完可见元素后才补隐藏元素的编号。跨窗口仍按原生标识及作用域分别绑定，批量输入中断时保留已分配编号。普通展示的 Rust 集合复制保留共享子对象、原始键、预先保留的副本、循环错误和预算检查位置。比较节点也由 Rust 按先序遍历构建，只有同次捕获的相同选区证据才允许省略正文的非活动选区。

原件 `cua-docs:evidence/sdk-rust-portable-semantics-20261110/numbering-preparation/README.zh-CN.md`。 内容摘要 `d4f23ed2dd251373`。

[同月目录](INDEX.md)

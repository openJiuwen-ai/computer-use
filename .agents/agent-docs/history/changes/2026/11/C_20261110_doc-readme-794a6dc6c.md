---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-portable-semantics-20261110/structural-diff/README.zh-CN.md"]
---

# 普通读取的结构差分和最终正文

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python 基线树为 670551a2f8d2799bdefa641d114563fd3ac493c3。生产代码验证树为 8cb3fe0c7e7bee0ecae6e89d9054a6f06bf8d86e，CPython 3.11 macOS debug 扩展指纹见 extension.sha256。定向测试使用该隔离源码，并从工作树读取更新后的原生差分测试。

Rust 执行作用域配对、引用与深度验证、变化和缺失排序、祖先及关联上下文传播，并区分采集不完整与确认移除。最终正文仍分别处理明细、完整树、差分和局部刷新。跨作用域关联沿用原来规则，本作用域优先，跨作用域仅接受唯一候选。

原件 `cua-docs:evidence/sdk-rust-portable-semantics-20261110/structural-diff/README.zh-CN.md`。 内容摘要 `372bc31789d240c8`。

[同月目录](INDEX.md)

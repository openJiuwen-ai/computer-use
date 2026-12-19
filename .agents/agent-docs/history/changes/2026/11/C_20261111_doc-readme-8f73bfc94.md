---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-instance-scope-20261111/README.zh-CN.md"]
---

# SDK 应用与窗口范围迁移验证

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

将应用目录归并、允许的窗口集合、观察主窗口选择、目录刷新、应用发现和启动观察衔接从 Python 移入 Rust。Python 保留函数入口和调用真实读取方法的宿主回调。各阶段在原 Python 任务中等待，原有错误和回调上下文沿同一条调用链传播。

原始冻结树 670551a2f8d2799bdefa641d114563fd3ac493c3。

原件涉及 对照版本、等价检查。

原件 `cua-docs:evidence/sdk-rust-instance-scope-20261111/README.zh-CN.md`。 内容摘要 `3f66284b0303a199`。

[同月目录](INDEX.md)

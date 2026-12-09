---
topics: ["action-receipts"]
sources: ["cua-programmatic-toolkit:docs/research/control/write-dispatch-cua-driver-2026-10-23.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# CUA / cua-driver 写入派发源码调查

研发或验收记录。日期 2026-10-23 采用来源文件或批次日期。

主要实现：libs/cua-driver/rust/crates/platform-windows/src/tools/impl_.rs；底层 input/{mouse,keyboard,inject,delivery}.rs，UIA 引用来自 snapshot retain/admission。

registry 的 PID-only Window guard 先根据真实窗口候选消歧，支持 token / snapshot 解析，不应直接把工具函数内部的 windows.first() 当作所有调用的最终公开行为。

## 验证及边界

Microsoft SetForegroundWindow：激活受前台限制，即使符合条件仍可被拒；不能从一个BOOL推导业务完成。

Microsoft AttachThreadInput：共享input state，call后key state reset、queue与desktop约束。上游“借FG token”是实现技巧解释，非官方可靠激活合同。

原件涉及 版本与实现边界、1. Windows Rust：目标与入口、1.1 click 不是统一鼠标语义、1.2 后台 PostMessage 的完整步骤、1.3 前台激活细节：AttachThreadInput + no-name key、1.4 前台鼠标顺序和清理。

原件 `cua-programmatic-toolkit:docs/research/control/write-dispatch-cua-driver-2026-10-23.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `eff22a3ee4ceb52d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/research/control/write-dispatch-cua-driver-2026-10-23.zh-CN.md)

[同月目录](INDEX.md)

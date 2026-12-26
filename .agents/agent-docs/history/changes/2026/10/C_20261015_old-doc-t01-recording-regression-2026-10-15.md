---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/research/control/t01-recording-regression-2026-10-15.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# T01 旧录屏对应记录与当前版本回退检查

研发或验收记录。日期 2026-10-15 采用来源文件或批次日期。

旧步骤 89、96 分别对两份发票执行九次指定元素输入：

18 次输入均返回 verified。原生日志明确记录：

## 机制与选择

根本问题是：重写保留并细分了原生动作、边界检查和通信流程，但没有完整承接旧执行层的控件语义与状态维护。 模型因此重新承担找内部编辑器、点击建立光标、保持变量间目录一致和更新引用等工作。增加准备／检查次数，并不自动带来更完整的操作能力。

源码历史也显示这些差异不都来自最后一次清理：内部编辑器反查在 f632ff7c9 引入，732f5f6d1保留了仅穿过布局节点的限制；AX 聚焦准备主要来自 418295486；泛化的 click → AXPress 映射可追溯到 12a340a7b；每次观察重新编号是 58fce35b9 引入。以上是相关代码的来源，不冒充对每个提交做过桌面二分验收。

## 验证及边界

旧版输入、当前焦点父链及邮件步骤摘录

原始日志文件大小及 SHA-256

原件 `cua-programmatic-toolkit:docs/research/control/t01-recording-regression-2026-10-15.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `1c8dbb5ccee5a0e4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/control/t01-recording-regression-2026-10-15.zh-CN.md)

[同月目录](INDEX.md)

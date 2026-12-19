---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/design/request-deadline.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v5 调用期限、取消与清理

设计或调查。日期 2026-10-20 采用Git 提交日期。

本页说明 Python 到原生驱动的生命周期；通信协议定义消息，执行 SDD记录平台机制。旧 readApp 阶段预算规则保留于历史快照，不作为 v5 的调度实现。

CallLifecycle用单调时钟建立一次调用的期限，接受 1–120000 ms。连接、窗口发现、查询、准备和执行共用剩余时间，不为每个原生 RPC 重新分配完整预算。阶段可进一步缩小期限，不能延长原调用。一个调用可有顺序执行的多个 read／write operation，但不允许并行借用同一调用的预算或在 read operation 内升级为 write。

## 验证及边界

协议和机制测试覆盖期限、协作取消、终结响应交错、去重、并发拒绝、部分派发、清理失败退役及旧进程退出。真实桌面验收另检查输入效果和用户约束；一次 RPC 返回成功不能替代应用效果验证。当前证据见实施账本。

长文本连续输入的主队列饥饿、实际取消与新会话恢复见 2026-10-16 验收。

原件涉及 一个公开调用的预算、请求超时和取消、读取与写入的区别、验收边界。

原件 `cua-programmatic-toolkit:docs/design/request-deadline.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `3e1abe1faada4a22`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/design/request-deadline.md)

[同月目录](INDEX.md)

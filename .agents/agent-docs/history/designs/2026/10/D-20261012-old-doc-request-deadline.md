---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v4-py/request-deadline.md", "document-revision:343adf4330289d6944b75e4a0d3aba9d7ab97a2d"]
---

# 请求期限与会话保留

设计或调查。日期 2026-10-12 采用Git 提交日期。

> 历史快照：2026-10-12 从 b3f8381 保存。正文包含 v4-py／协议 3 以及迁移期补充，不代表当前默认实现。现行说明见总体设计。

本页补充总体设计中的请求生命周期和协议的时限约定。工作预算耗尽并不等于后端卡死：客户端先请求取消，等待原请求清理并返回；只有后端没有在有界宽限内给出终结响应时，才关闭原生会话。

## 验证及边界

已使用无 GUI 的真实协议进程验证：协作取消后返回 deadline 错误、部分输入回执、取消后到达的成功回执、清理期间拒绝并行请求、单次发送、协议损坏立即失效、冷启动握手预算、缺失 cancel 能力、忽略 cancel/SIGTERM 的进程强制退役，以及旧退出定时器不影响新进程。自动观察队列及其专用预算已删除。

本节验证的是客户端协议和进程生命周期，不是各个业务应用的桌面验收。原生还必须共享阶段剩余预算、停止过期采集并正确传播取消；客户端宽限本身不能让不可取消的系统 API 提前返回。后端若不在宽限内收敛，连接仍会被关闭；不会保证所有超时都保留会话。定时器也受运行环境调度影响，不是硬实时保证。

原件涉及 客户端行为、显式读取、原生观察预算、验证范围。

原件 `cua-programmatic-toolkit:docs/archive/designs/v4-py/request-deadline.md`。 版本 `343adf4330289d6944b75e4a0d3aba9d7ab97a2d`。 内容摘要 `211e8527fd8f96f9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/343adf4330289d6944b75e4a0d3aba9d7ab97a2d/docs/archive/designs/v4-py/request-deadline.md)

[同月目录](INDEX.md)

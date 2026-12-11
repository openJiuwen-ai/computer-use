---
topics: ["window-observation", "performance"]
relations:
  related: ["I_20261113_cua-0366-read-post-ax-main-cost"]
sources: ["cua-docs:read-current-cost-20261113.zh-CN.md"]
---

# 当前 AX 读取管线的非 AX 耗时

研发或验收记录。日期 2026-11-13 采用来源文件或批次日期。

2026 年 11 月 13 日，以性能 PR #23 已推送的 4eb967a5 为主基准，另测当前工作树 efficiency-rust@90ffb4bf。平台为 macOS 26.6.1 ARM64。PR 使用从该提交隔离重建的 Swift 6.4.2 Release 驱动、Rust 1.85.1 Release 扩展和 CPython 3.12.14。完整迁移分支使用对应源码构建的 Swift 驱动、先前验收过的同树 Rust 扩展和 CPython 3.11.16。插桩位于临时构建和采样进程，源码工作树只读。 构建指纹与逐次统计

实机使用真实 MCP stdio 和默认诊断，另测无诊断回调的 SDK 直调。只读取已运行的 App，保持默认后台观察。每组先预热两次，再对一次显式 app.read(view="tree") 计时。系统 AX 时间由驱动叶 API 探针直接测得，包括目录、菜单、主树和窗口 ID 查询。逐样本用端到端墙钟减去该次 AX 用时，再求分位数。所测 AX 调用无重叠。飞书主窗每轮取得 230 个节点，采集范围均为部分，表中的全量指交付完整正文。腾讯会议当时只给出菜单范围，Finder 样本只给出窗口目录，这两组未纳入主窗测量。截图、写入与模型请求属于另一个计时范围。

原件涉及 实机墙钟、同一次主窗 read 的时间线、固定大树回放、现成实现的交叉对照、优化价值。

原件 `cua-docs:read-current-cost-20261113.zh-CN.md`。 内容摘要 `fd5d56f68e41c7da`。

[相关 · \[macOS\] macOS 大树读取的 AX 之外成本显著](../../../issues/2026/11/I_20261113_cua-0366-read-post-ax-main-cost.md) · [同月目录](INDEX.md)

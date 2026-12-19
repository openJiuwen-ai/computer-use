---
topics: ["window-observation", "performance"]
sources: ["cua-docs:pr-large-tree-read-20261113.zh-CN.md"]
---

# 性能 PR：1,229 节点实机 AX 读取

研发或验收记录。日期 2026-11-13 采用来源文件或批次日期。

2026 年 11 月 13 日。用上一轮性能 PR #23 的同一份 4eb967a5 Release 驱动和 Rust 扩展，在 macOS 26.6.1 ARM64、CPython 3.12.14 上实测。驱动和扩展的 SHA-256 与上一轮逐一核对相同。目标是 Chrome 157.0.8103.78 的隔离测试窗口，打开固定的本地 HTML 仪表盘，启用浏览器的渲染器无障碍支持。页面内容为生成的测试数据，SDK 仍通过 Swift 调用系统 AX 实际采集。

SDK 直调和 MCP 各预热 3 次、计量 16 次。每次显式 app.read(view="tree", full=True)，默认后台观察，使用 15 条驱动命令；每次主树均为 1,229 节点。SDK 标记采集覆盖为部分，完整正文模式不会改变覆盖。每次主树回包约 18.66 MB（十进制），15 条回包总计约 18.88 MB；SDK 正文约 49.6 KB。直调正文出现两种等长哈希，经 MCP 的正文哈希全部一致。此次固定的是页面、节点规模和执行口径；两种客户端的正文不作为等价性验收。测试窗口的启动和关闭均在采样外。

原件 `cua-docs:pr-large-tree-read-20261113.zh-CN.md`。 内容摘要 `21ed58b1988834fe`。

[同月目录](INDEX.md)

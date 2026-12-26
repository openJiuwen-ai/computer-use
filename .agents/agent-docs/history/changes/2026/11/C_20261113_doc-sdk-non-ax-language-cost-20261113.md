---
topics: ["window-observation", "performance"]
sources: ["cua-docs:sdk-non-ax-language-cost-20261113.zh-CN.md"]
---

# SDK 无障碍读取：按 Rust 与非 Rust 拆分的非 AX 耗时

研发或验收记录。日期 2026-11-13 采用来源文件或批次日期。

2026 年 11 月 13 日。延续当前读取耗时调查，实测 PR #23 的 4eb967a5 和当前工作树 efficiency-rust@90ffb4bf。平台是 macOS 26.6.1 ARM64。每次显式读取飞书主窗，无障碍主树 230 节点、覆盖为部分，15 条驱动命令；“全量”指此次交付完整正文。采样只观察，不截图、不置前、不执行输入。各组预热后采样，插桩在隔离的构建和进程中。

“SDK 非 AX”在每次 app.read(view="tree", full=True) 的墙钟上减去该次实际系统 AX 调用的叶级累计时间，包括 AX 窗口目录和 ID 查询。“经 MCP”只算 MCP 工作进程内的 SDK read，包括发生在这个调用内的诊断发送和正文准备；MCP 外层传送、监督进程处理以及模型请求不在表内。直调的 .text 为惰性属性，第一次另用约 2 ms。每格 P50 / P90，单位 ms；P90 为最近秩。分位数各自取样，表中各行的中位数或 P90 不必精确相加。

原件涉及 实机总览、PR：Rust 部分、PR：非 Rust 部分、完整 Rust 分支、固定大树回放：SDK 成本如何随树长大。

原件 `cua-docs:sdk-non-ax-language-cost-20261113.zh-CN.md`。 内容摘要 `ce607935788187ef`。

[同月目录](INDEX.md)

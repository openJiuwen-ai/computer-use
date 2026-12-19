---
topics: ["performance"]
sources: ["cua-docs:sdk-rust-tencent-same-instruction-latency-20261112.zh-CN.md"]
---

# 腾讯会议相同指令的迁移前后耗时

研发或验收记录。日期 2026-11-12 采用来源文件或批次日期。

2026 年 11 月 10 日 11:14 和 11 月 12 日 14:10 的用户指令逐字相同。两轮均用 deepseek-flash、CPython 3.11.16 和同一个签名 macOS 驱动，驱动 SHA-256 以 01f2c9a768 开头。11 月 12 日运行记录的工作树内容指纹与当前源码一致，当前扩展为 Rust SDK 合同 38。两轮均提交了会议，并显式读到“预定成功”。计时从用户消息到首次收到该成功提示的工具结果。后续设置复核的终点不同，11 月 12 日的记录止于读取详情窗口时的 FixedWindowUnconfirmed。

模型脚本显式 sleep() 累计 · 18.50 s · 4.50 s

原件涉及 DeepAgent 实际任务、相同 SDK 调用的对照。

原件 `cua-docs:sdk-rust-tencent-same-instruction-latency-20261112.zh-CN.md`。 内容摘要 `4c8029b166eb05ff`。

[同月目录](INDEX.md)

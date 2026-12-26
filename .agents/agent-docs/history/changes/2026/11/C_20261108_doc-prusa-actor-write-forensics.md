---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D15-076/attempt-001/evidence/prusa-actor-write-forensics.zh-CN.md"]
---

# D15-076 · PrusaSlicer 导出与文件名写入取证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 实跑源码为 77d74851538a64936398e2b12c0658b4061f3b2a，驱动 SHA-256 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75。PrusaSlicer 2.9.6 自有实例 PID 28808，主窗 CG9589。MCP executionId 对应本文 e 编号。原生日志 SHA-256 a726c27238b285ba1bfff66fe2a0cb40c2c27d83e14733b44b7a912badf96b63，以下行号指归档内 JSONL。

e9 切片后交付 Export G-code Element 204。e10 请求 270 的写前目录只有原窗口 0 和附属原生窗 2。请求 273 在原 scope0 的 AXButton t200 上同时提供就绪的 AXPress 和定向鼠标。请求 274 只选 AXPress，对原自有 PID 调用一次。

原件涉及 导出点击及后续观察、两次文件名写入、可落地的改进。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D15-076/attempt-001/evidence/prusa-actor-write-forensics.zh-CN.md`。 内容摘要 `7b3e7f32296b916f`。

[同月目录](INDEX.md)

---
topics: ["verification"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/static-acceptance/README.md"]
---

# 静态边界与完整单元测试

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

B0 为 multi-window-popup-ga/computer-use@68b58dc，候选为 6c03/computer-use 的同 SHA 加本轮工程修改。此目录由验收汇总任务生成，没有操作桌面或修改产品代码。

protected-paths.json：与阶段 0 清单、只读 B0 和当前候选逐文件 SHA-256 对照。635 个平台文件、98 个写入文件、4 个实例范围文件全部相同；另核对 147 个全局输入、原现场查询、读取采集／交付和 MCP 输出等关键文件。受保护目录无新增未跟踪文件或 diff。

## 验证及边界

命令为候选 .venv/bin/python -m pytest tests/unit_tests -o addopts= -q。首次结果为 6 failed、2018 passed、1 skipped、120 subtests passed，32.21 s；外层完整命令约 32.48 s。

失败均位于原 test_interaction_composition.py：旧 SimpleNamespace fixture 没有新的局部缓存字段，且旧 lookup scope 使用未注册 object 占位，由 mock FindElementPipeline 避开了真实 owner 状态。新缓存的失效处理访问 owner 状态后，一项 incomplete 期望之前先得到 stale_target。实现者仅补齐 fixture 缓存状态，并以已注册 SurfaceOwner 代替 object 占位。原错误码和行为断言保留，没有为测试改变产品逻辑。

原件涉及 完整测试结果、最终 DisplayTree memo 版本、separate_details 追加后最终检查。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/static-acceptance/README.md`。 内容摘要 `0e70e3b485c9516c`。

[同月目录](INDEX.md)

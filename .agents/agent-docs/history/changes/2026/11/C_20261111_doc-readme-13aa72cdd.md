---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-pipeline-repeat-scope-20261111/README.zh-CN.md"]
---

# Rust SDK 通用 Repeat 与 Scope 验证

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

固定窗口图像刷新和应用启动目录使用 Repeat。查找、读写资源租约与菜单图使用 Scope。Rust 持有迭代编号、每轮 Control、Gate 和观察者调用、动态迭代上限及结果判断，异步循环由原宿主任务等待循环体。Scope 在 Rust 调用工厂、按 _aenter_ 选择协议，并在进入资源后查询实际子节点。Python 宿主执行解释器原生 with、async with 和等待。

冻结版的异步 Scope 在 _aexit_ 抑制异常后会继续尝试同一管理器的同步上下文。双协议管理器会再次调用子节点，仅支持异步的管理器会报告同步协议错误。首版候选沿用普通异步宿主包装并提前结束，48 个专用案例中的两例发现差异。候选恢复了这个控制流。新增用例在首版候选断言 None != 'sync resource'，在最终候选通过。

原件 `cua-docs:evidence/sdk-rust-pipeline-repeat-scope-20261111/README.zh-CN.md`。 内容摘要 `0913f4e12c297d89`。

[同月目录](INDEX.md)

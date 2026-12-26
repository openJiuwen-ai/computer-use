---
topics: ["architecture"]
sources: ["cua-docs:jit-compilation/compile-app-real-calculator-20261207.zh-CN.md"]
---

# [macOS] Compile 应用经验类重构及 macOS 计算器实测

研发或验收记录。日期 2026-12-07 采用来源文件或批次日期。

2026 年 12 月 7 日。实施基线为 d2177a922cc7，测量使用该工作树的修改与模型 deepseek-flash。

参考 Agent 通过正常对话完成加法，把方法写进已有的 Calculator(App)，并发布了一份可加载的 Python 类。用户默认库已启用修订 88ae35363206，公开接口为 read_display() -> int 和 calculate_add(x: int, y: int) -> int。同一份源码在默认用户库另行验收后发布。已发布的完整类 · 五组加法的最终验收

## 验证及边界

环境为 macOS 26.6.1 arm64、Python 3.11.16、MCP 1.30.0、openJiuwen 0.1.21。实机驱动 SHA-256 为 f2b9507cff017c88baf81b9e5e0b52268f1cbb9b7f0c53f14f193e8ad3912c71。构建的 macOS wheel 包含原生驱动、MCP 经验库与 Skill。用户生成的 Calculator 源码只位于个人经验库和基准目录。模块与驱动记录 · wheel 检查

单元测试、读写架构边界及 MCP worker 回归结果为 464 passed, 3 skipped, 20 warnings, 7 subtests passed in 39.45s。另外检查的旧文本输入资格测试中，3 项在未修改基线和本工作树上同样失败，涉及值替换准备与编辑接收者探测。本轮测试 · 基线重现

原件涉及 用户如何使用、经验类的编写、验证和交付、真实任务和故障复现、配对性能、修正提示后的逐对结果、编写成本与适用范围。

原件 `cua-docs:jit-compilation/compile-app-real-calculator-20261207.zh-CN.md`。 内容摘要 `9bc133f93b8eba5a`。

[同月目录](INDEX.md)

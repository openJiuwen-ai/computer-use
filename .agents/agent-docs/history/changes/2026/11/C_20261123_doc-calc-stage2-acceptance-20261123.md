---
topics: ["verification"]
sources: ["cua-docs:jit-compilation/calc-stage2-acceptance-20261123.zh-CN.md"]
---

# Calc 应用包第二阶段实机配对验收

研发或验收记录。日期 2026-11-23 采用来源标明的日期。

2026-11-23，macOS 26.6.1（25G76），Apple Silicon，LibreOffice [网络地址]，deepseek-flash。验收使用当前工作树的同步 SDK、本机 MCP 和可丢弃的工作簿。每次请求的参数、冻结文件 SHA-256、选区、工具展示次数、运行版本及计数均保存在配对数据。

在默认选区的 A、B 两组共 6 对中，启用 Compile 有 5 次完整完成；对照臂有 0 次完整完成。启用臂在 4 次请求中实际调用已发布方法。其余 2 次均向模型展示了方法，其中 1 次经常规操作完成。默认选区提高了自动化执行难度，跨组比较同时受迭代预算和工具描述变化影响。

## 验证及边界

C 组运行版本为 b67e954b07934e5686aa730969136ac0，发布验收给出以下三项实机结果。

positive · Samples!B2:B3／3 · succeeded · confirmed

原件涉及 试验设计与通过条件、逐对结果、模型究竟看到了什么、生成成本与配对收益、未配对请求与准备失败、修订版本的发布验收。

原件 `cua-docs:jit-compilation/calc-stage2-acceptance-20261123.zh-CN.md`。 内容摘要 `2842294871674953`。

[同月目录](INDEX.md)

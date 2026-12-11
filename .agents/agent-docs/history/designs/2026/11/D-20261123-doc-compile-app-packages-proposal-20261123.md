---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:jit-compilation/compile-app-packages-proposal-20261123.zh-CN.md"]
---

# Compile 应用包方案：使用场景、实现路线与 GA 验收

设计或调查。日期 2026-11-23 采用来源文件或批次日期。

我建议把 Compile 做成 Agent 可以通过正常工作逐渐积累的 Python 应用库。用户照常对话、照常让 Agent 操作电脑。说一句“把刚才这个操作编译一下”，库里就多一个有名字、有参数、可验证的方法。下一次任务用得上它时，Agent 自己找到并调用。

应用是组织单位，方法是编译、发布和验证单位，一次用户任务可以组合多个方法。 Compile 归 computer_use_agent，engine 继续提供同步 Python SDK。首版可以用计算器跑通完整体验，用 Calc 检验真实效率收益，再用会议提交检验故障恢复。

## 验证及边界

第一阶段：计算器完整闭环 · 自然对话触发编译，生成可导入的 Calculator 包，按方法发布，新会话自然复用，支持修订。 · 使用新的操作数、重启 Agent、重开应用、改变元素 ID。Python 与 Agent 都得到实际显示值。故意让函数返回旧值，验证必须失败。

第二阶段：Calc 证明收益 · 生成 Calc.format_number_range()，验证文件写入、部分任务匹配和多方法共存。 · 在相同初态下，交替运行启用和禁用 Compile 的自然请求。换文件、表名、区域和精度，独立核对格式、原值及相邻区域。

原件 `cua-docs:jit-compilation/compile-app-packages-proposal-20261123.zh-CN.md`。 内容摘要 `3fc76596e37d5c2c`。

[同月目录](INDEX.md)

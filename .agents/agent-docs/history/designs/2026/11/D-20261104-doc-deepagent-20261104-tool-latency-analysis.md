---
topics: ["agent-integration", "performance"]
relations:
  related: ["I_20261104_cua-0038-cross-scope-search-budget", "I_20261104_cua-0039-render-root-duplicate-facts", "I_20261104_cua-0040-eager-full-diagnostics", "I_20261104_cua-0041-native-write-stage-cost"]
sources: ["cua-docs:deepagent-20261104-tool-latency-analysis.zh-CN.md"]
---

# DeepAgent 2026-11-04：工具自身时延分析与整改提案

设计或调查。日期 2026-11-04 采用来源标明的日期。

SDK／MCP工具自身存在显著性能缺陷，应列入GA阻断项。 前一份复盘强调了模型往返成本，但不能据此弱化工具本身5–10秒的问题。普通名称定位、读取和点击后的观察不应常态耗时数秒。

分析运行 20261104T021318Z-718f6d31，67次工具调用。工具元数据 durationMs 的中位数约1.105秒，P95约9.0秒，39次超过1秒、8次超过5秒。这不是模型生成下一步代码的时间。

## 机制与选择

NativePointerUnit.validate()在每个event前调用共享边界、进程／窗口／远端接收者确认及readiness；部分项目可能重复取得相同事实。应补充以下阶段计时后逐项合并：

原目标／模态边界，窗口身份与当前几何。

## 验证及边界

performance-accounting.json：67次工具、1455条原生命令、已配对pipeline区间及输出里程碑。pipeline区间有包含／重叠关系，不能把父子时长相加。

analyze_tool_performance.py：只读日志解析，无SDK连接；显式sleep静态记录需结合执行进度，本文已排除#56未执行的sleep。

原件 `cua-docs:deepagent-20261104-tool-latency-analysis.zh-CN.md`。 内容摘要 `3e553fd4402fd0ff`。

[相关 · 跨范围名称查找在无关窗口耗尽 3 秒](../../../issues/2026/11/I_20261104_cua-0038-cross-scope-search-budget.md) · [相关 · 各展示根重复加工同一不可变观察事实](../../../issues/2026/11/I_20261104_cua-0039-render-root-duplicate-facts.md) · [相关 · 普通与 diff 读取仍生成未请求的完整详情](../../../issues/2026/11/I_20261104_cua-0040-eager-full-diagnostics.md) · [同月目录](INDEX.md)

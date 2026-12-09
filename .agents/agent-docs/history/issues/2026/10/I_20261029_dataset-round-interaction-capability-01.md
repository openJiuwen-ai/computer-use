---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-interaction-capability-01-modifier-click"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-84"]
---

# [macOS] 批次复盘 · INTERACTION-CAPABILITY-01：公开修饰键点击表达能力

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 能力需求候选，待评估；未改API/实现，不是已确认执行缺陷。

状态依据 · 公开ClickOption只有button/count，没有原子modifier-click表达；pressKey完整chord不提供跨调用Shift生命周期。任务可先通过Invert Selection探索，故尚非已确认必需的执行缺陷。

余项 · 真实任务若证明必要，再评估最小跨平台modifier-click合同及目标/模式/原子释放/已发不重放；不能私有注入拼接。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-84`。

[相关 · INTERACTION-CAPABILITY-01：公开修饰键点击表达能力](../11/I_20261104_src-interaction-capability-01-modifier-click.md) · [同月目录](INDEX.md)

---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0241_cua-0421-d12-003-audacity-selection-digit-click"]
sources: ["cua_issues:issues/CUA-0421/issue.md#L42"]
---

# [macOS] Audacity 选区秒位元素点击未聚焦 · 调查与处置补记

原卡 `CUA-0421` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为元素点击等价性。 P3。

Audacity 秒位元素由 SDK 选择 AXPress，原生泛型错误后复读确认焦点仍在音轨。对同一已观察秒位派发一次定向坐标点击，按键随后实际改变了秒值。

原轨迹第 7 到 10 步给出原 AX 错误、无焦点变化及同窗口同目标替代输入。原生不重放的处理保留，待修的是声明的 AXPress 如何获得普通点击资格。

原件 `cua_issues:issues/CUA-0421/issue.md#L42`。

[原记录 · \[macOS\] Audacity 选区秒位元素点击未聚焦](I_20261208_0241_cua-0421-d12-003-audacity-selection-digit-click.md) · [同月目录](INDEX.md)

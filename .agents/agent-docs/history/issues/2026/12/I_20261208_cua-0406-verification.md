---
topics: ["verification"]
relations:
  verifies: ["I_20261208_0026_cua-0406-d01-004-dependent-toggle-observation"]
sources: ["cua_issues:issues/CUA-0406/verification.md"]
---

# [macOS] 系统设置验收解析器漏读禁用但已选中的联动开关 · 复验

CUA-0406 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为显示开关的验收解析。本批评分解析保留控件类型后的 disabled 修饰，单独读其复选状态。复核轮记录两个系统值开启、独立桌面通知及恢复原值。原轮 SDK 已返回被联动禁用且选中的控件。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D01-004/attempt-002/control/attempt.json

来源 `cua_issues:issues/CUA-0406/verification.md`。

[复验对象 · \[macOS\] 系统设置验收解析器漏读禁用但已选中的联动开关](I_20261208_0026_cua-0406-d01-004-dependent-toggle-observation.md) · [同月目录](INDEX.md)

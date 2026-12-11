---
topics: ["verification"]
relations:
  verifies: ["I_20261208_0359_cua-0432-d12-011-script-project-path-assertion"]
sources: ["cua_issues:issues/CUA-0432/verification.md"]
---

# [macOS] REAPER 首次运行夹具 Lua 时工程路径断言失败 · 复验

CUA-0432 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为独立工作文件的绑定。原 Lua 已被应用触发，失败来自固定输出路径与当时工作工程不一致。本批夹具生成脚本时传入实际测试工程路径，仍核对工程和预期空轨。独立核实三个 Take、每个分界 50 ms 以及实际录音产物。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D12-011/attempt-001/control/attempt.json

来源 `cua_issues:issues/CUA-0432/verification.md`。

[复验对象 · \[macOS\] REAPER 首次运行夹具 Lua 时工程路径断言失败](I_20261208_0359_cua-0432-d12-011-script-project-path-assertion.md) · [同月目录](INDEX.md)

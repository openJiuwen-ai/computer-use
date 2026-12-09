---
topics: ["verification"]
relations:
  verifies: ["I_20261207_2112_cua-0387-d03-037-fixture-history-database"]
sources: ["cua_issues:issues/CUA-0387/verification.md"]
---

# [macOS] Chrome 历史夹具在数据库加锁或访问未落盘时未建立初态 · 复验

CUA-0387 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为测试数据写盘。夹具先触发隔离访问并完整关闭浏览器，再检查唯一合成 visit、修改其时间并重开历史页。成功轮核对了返回的页面地址。原故障发生在访问落盘阶段，早于 SDK 搜索操作。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D03-037/attempt-007/control/attempt.json

来源 `cua_issues:issues/CUA-0387/verification.md`。

[复验对象 · \[macOS\] Chrome 历史夹具在数据库加锁或访问未落盘时未建立初态](I_20261207_2112_cua-0387-d03-037-fixture-history-database.md) · [同月目录](INDEX.md)

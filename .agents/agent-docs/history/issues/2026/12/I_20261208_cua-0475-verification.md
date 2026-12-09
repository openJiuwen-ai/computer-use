---
topics: ["verification"]
relations:
  verifies: ["I_20261208_cua-0475"]
sources: ["cua_issues:issues/CUA-0475/verification.md"]
---

# [macOS] 验证在业务写入后失败，重试同一草稿产生三笔真实扣款 · 复验

CUA-0475 的复验。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，批次 os-omni-macos-2026-12-07。使用 macOS 15.2 客体的正式第 2 题初始化、实际发布的 Actual 方法 da5dbeb0 与固定候选 f0214a0ca8576c420f8159d00e6566b76a238c3a。隔离新建账户、收款人与分类，通过原界面执行 add_payment。独立只读查询 budget SQLite。

第一次核验故意让附加断言失败，第二次核验后在调用方访问错误键，第三次重查。三次后真实支付只有一笔 −500 分，余额从 50.00 到 45.00。独立 TextEdit 用例也仅保存一次。正式批次原评分保留。

原始收款人、分类、行标识与金额

来源 `cua_issues:issues/CUA-0475/verification.md`。

[复验对象 · \[macOS\] 验证在业务写入后失败，重试同一草稿产生三笔真实扣款](I_20261208_cua-0475.md) · [同月目录](INDEX.md)

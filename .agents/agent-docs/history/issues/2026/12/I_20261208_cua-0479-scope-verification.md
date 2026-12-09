---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_cua-0479"]
sources: ["cua_issues:issues/CUA-0479/scope-verification.md"]
---

# [macOS] 经验推荐按应用或字面名称命中，错误暴露其他工作区或读写意图 · 后续记录

CUA-0479 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 发现及复验，批次 os-omni-macos-2026-12-07。版本 171baa21833ab714b8668c905618d2f05ef9d7b8。五种原始意图（含否定、文件名、同应用另一工作面和明确日历写入）均没有隐式推荐写方法。实际绑定应用后只提示一次目录入口，显式查询返回该应用的 change_calendar(view) 和调用方式。 原作者仍可显式搜索方法。四个原缺陷断言先失败，相关 86 项测试通过，完整 Python 套件 4400 项通过、15 项跳过。当前证据覆盖宿主、注册库与实际绑定结果，未重新计量模型自然采用率。

逐种意图及目录数据

来源 `cua_issues:issues/CUA-0479/scope-verification.md`。

[原记录 · \[macOS\] 经验推荐按应用或字面名称命中，错误暴露其他工作区或读写意图](I_20261208_cua-0479.md) · [同月目录](INDEX.md)

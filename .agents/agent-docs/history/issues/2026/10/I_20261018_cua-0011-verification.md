---
topics: ["window-observation", "performance"]
relations:
  verifies: ["I_20261018_cua-0011"]
sources: ["cua_issues:windows/issues/CUA-0011/verification.md"]
---

# [Windows] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树 · 复验

CUA-0011 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。当前生产采集器短期限 8 断言通过；C5 记录的 29 个产品源文件在 C6 中仅 query.py 不同，读取与 UIA 事务实现一致。继承 C5 Outlook 三次新环境和腾讯同会话三次页面实效，明确未在本批重跑该业务流程。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0011/verification.md`。

[复验对象 · \[Windows\] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树](I_20261018_cua-0011.md) · [同月目录](INDEX.md)

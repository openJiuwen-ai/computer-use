---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/experience-generation-revalidation-20260929.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d", "cua-programmatic-toolkit:docs/archive/acceptance/experience-generation-revalidation-20260929.zh-CN.md"]
---

# 经验生成端到端复验（2026-09-29）

研发或验收记录。日期 2026-09-29 采用来源文件或批次日期。

使用当前 ReAct Agent、实际配置的 deepseek-flash、本机 shared 后端以及全新的隔离包目录。仅操作计算器当前表达式；不发送邮件、不修改业务文件、不覆盖用户已安装经验，也不修改常用模型配置的 learning 开关。

验收目标：来源任务 → 模型自行编写函数及用例 → 验证确切版本 → 发布 → 新 Agent/MCP 会话通过 README 发现并 import → 独立观察实际结果。未向模型提供手写候选函数或既有计算器示例包。

## 机制与选择

本机证据：.artifacts/learning-acceptance-1790655043218/。

模型完成了 17+26=43，并在任务阶段自行编写临时加法函数，验证不同正例与非法参数。整理阶段继续主动编写 addIntegers(a,b) 的完整包、README、两个正例和两个反例。然而 16 轮整理预算耗尽，仅留下草稿，没有发布：

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/experience-generation-revalidation-20260929.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `2073e7ce9e61da16`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/agent/experience-generation-revalidation-20260929.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/unicode-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# [macOS] macOS Unicode 输入交付验收

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

本验收直接检查接收应用里的真实文字与原生回调，用来区分“事件已派发”“应用收到文字”和“文字落入正确控件”。它不改变 Agent API，也不把 AX 聚焦成功或事件构造成功当成编辑完成。

## 验证及边界

保留 exclusive 原有校验顺序后，最终构建的输入源码 SHA-256 为 72ad1f61730ea445e3871783cc835cf5f443e0c589b9b4f1aa561ee8654537da，驱动为 84e3c81772d86f9cee041e7333d5798bfc6d4889355d1de0f43d2dca604ce9c2；运行前单独记录于 task10-input-order/build-identity.json。构建和 macOS 原生测试通过，shared 原生回归再次完成八次输入；158 个样本覆盖首尾、最大间隔 73ms，四项保持。

随后以已配置的 deepseek-flash 运行 OSWorld 第 10 题的新副本，28 次调用、173.240 秒后因重复窗口聚焦失败人工停止。没有进入任何正文 typeText 或 paste，因此这轮不能用于证明新输入时序成功或失败。报告和源表的前后字节完全相同，目标表未生成，业务验收失败；没有沿用此前成功任务的结果充数。完整轨迹和四张不同截图另行审阅，见 OSWorld 后续验收。

原件涉及 运行原生回归、2026-09-26：真实 Writer 反例与候选边界、后续：保留逐字符输入，调整接收者检查顺序、最终构建回归与完整任务边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/unicode-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `17152d67e5ba96f5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/unicode-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)

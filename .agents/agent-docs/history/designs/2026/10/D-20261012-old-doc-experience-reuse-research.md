---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/experience/experience-reuse-research.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 程序化经验复用：相关工作与设计依据

设计或调查。日期 2026-10-12 采用Git 提交日期。

进一步核对发现，它的核心是先探索应用拓扑，将稳定页面模板与动态数据分离；任务执行时把里程碑连接成程序。运行时按计划节点区分代码错误与界面定位错误，局部修正并更新状态机记忆。论文第 3–5 节

我们的生成器可以为每段函数保留“从什么状态到什么状态、哪里失败”，但不必先遍历整个 App。论文的节点执行/恢复假设不能替代桌面动作的效果检查；超时后不能认定节点没有修改界面，也不能照搬失败后多次重试的策略。本轮仍以论文为依据，未确认作者完整开源实现。

## 验证及边界

与相同 Agent、模型、任务、初始桌面状态比较。设置三组：无经验、只提供文字经验、提供可执行经验；同时记录首次学习与后续复用成本，避免把额外训练或环境探索开销隐藏起来。

优先测试真实表格任务，并更换路径、文件名、范围及空白分布；另测窗口移动、多个同名文档、意外弹窗、中途失败和会话重启。先检查正确性及无关区域未被修改，再比较模型调用、累计输入输出 token、GUI 动作数、重试和总耗时。

原件涉及 1. 相关工作的不同路线、ActionEngine、SkillWeaver、Voyager、Agent Workflow Memory、2. 本项目采用的组合。

原件 `cua-programmatic-toolkit:docs/research/experience/experience-reuse-research.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `575cce770f7c0dde`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/research/experience/experience-reuse-research.zh-CN.md)

[同月目录](INDEX.md)

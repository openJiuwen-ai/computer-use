---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/code-structure-and-call-flow.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 代码目录与主流程调用结构规划

设计或调查。日期 2026-10-20 采用来源标明的日期。

最终目标仍是尽可能让长期扩展的复杂度线性增长。目录主干直接对应「总 Pipeline → 分支 → 子 Pipeline → 规则」，共享基础按状态所有权独立组织。 新增规则主要修改所属分支、注册位置与直接依赖测试。

确定采用 interaction/ 作为一次电脑操作的完整流程域。总入口和读写子流程在同一目录下逐级展开，session/ 专门保存跨请求状态；不再把主管线放在 session、读写分支平铺在包根目录。

## 机制与选择

公共 Python 决定跨平台的操作路线；驱动按既有原生契约选择本地执行分支。未选分支不进行准备或输入，分支条件集中在对应 Pipeline 的选择阶段。

每个 Pass 一个文件。父 Pipeline 显式组合子 Pipeline；叶 Pass 不调用兄弟 Pass、不启动另一条管线。共用算法或系统机制进入具名支撑模块。

## 验证及边界

D5 在每个平台内部按以下顺序推进，每端独立提交；不先大面积搬文件再补行为基线。

D5a：登记基线 · 列出现有阶段、调用顺序、系统调用与等待、状态 Owner、异常和清理路径；保存必要的原生调用轨迹及输入回执

原件 `cua-programmatic-toolkit:docs/proposals/v6/code-structure-and-call-flow.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `f8f631182dc4a994`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v6/code-structure-and-call-flow.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/read-write-refactoring.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 读写架构重构：统一的层次化 Pipeline

设计或调查。日期 2026-10-19 采用来源标明的日期。

最终目标：在长期“发现问题／待优化点 → 修复／优化”的过程中，尽可能让扩展复杂度随功能数量线性增长，限制规则之间的相互侵入，防止代码结构持续腐化。

确定采用：读写主 Pipeline → 职责明确的子 Pipeline → 有类型、有副作用合同的 Pass。顺序、分支、有限回转和资源清理由管线结构表达；规则只处理声明的数据与操作，不自行跳转、重试或调用另一条路线。

## 机制与选择

RouteSelection / enumerate_routes · PURE · 当前原生合同、意图 → 语义匹配的候选；显式 native action 保持名称／描述匹配规则

RouteSelection / filter_route_history_policy · PURE · 候选、HostPolicy、尝试历史 → 当前可考虑路线；不重置历史

## 验证及边界

读取一致性：主文、details、来源、动作、关系、焦点／选区、编号、续读和 full／diff；时间变化只在无语义差异时归一。

写入轨迹：原目标、部件、接收者、候选优先级、系统调用参数与顺序、等待／重试和错误 effect。

原件 `cua-programmatic-toolkit:docs/proposals/v6/read-write-refactoring.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `0c956934c6524069`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v6/read-write-refactoring.zh-CN.md)

[同月目录](INDEX.md)

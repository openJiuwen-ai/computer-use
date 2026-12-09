---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/presentation-pass-ir.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# v6 Pipeline 数据契约与展示 IR

设计或调查。日期 2026-10-19 采用来源标明的日期。

目标是让以后新增或修复一种规则时，主要修改所属 Pass／子管线、必要的注册位置及相关测试，尽可能使扩展复杂度线性增长。 统一管线通过分域的数据合同合作，避免把所有流程绑定到一个不断增加字段的可变 context。

确定采用分域合同＋一种局部展示 IR：ReadPipeline、WritePipeline 的不同阶段传递各自明确的记录；CompressionPipeline 的树结构 Pass 共用 PresentationIR。统一执行模型不要求全项目共用一种 IR，也不为每个 Pass 创建一层 IR。

## 机制与选择

Gate 的输出采用封闭的有类型分支，不接受任意节点名／goto：

ReadDecision · Keep、RefreshTree、Recollect、Stop；携带明确原因、原范围及保留／丢弃的组件，消费现有共享额度

## 验证及边界

同一控件内确认的内部编辑器，只有满足已有值、选区和动作保护时才能合并展示。若选区从成员用于组合展示，PresentedValue 保留该成员来源；焦点摘要只能表达有证据的“在控件内部”，不能新增父控件输入就绪结论。

普通表格的行列、单元格地址、空值和独立编号不能当成普通布局包装。空值聚合发生在后续行级排版，仍包含所有原编号与地址。树形列表的单列 cell 包装与表格 cell 的区别由已有语义和表格上下文提供，不由压缩规则猜应用名称。

原件 `cua-programmatic-toolkit:docs/proposals/v6/presentation-pass-ir.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `cc7fccde12ffa44a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/proposals/v6/presentation-pass-ir.zh-CN.md)

[同月目录](INDEX.md)

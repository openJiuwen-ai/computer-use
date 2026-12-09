---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/maintenance/2026-09/repository-organization-plan.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 仓库整理方案

设计或调查。日期 2026-09-28 采用来源标明的日期。

让维护者能够快速找到一项能力的当前契约、实现位置、回归入口和已知限制。修改读取展示或操作执行时，能够判断影响范围，并保护已经验收过的行为。

按“文档收口 → 测试与构建入口归整 → TypeScript 职责拆分 → 原生后端职责拆分 → 清理重复内容”的顺序实施。保持 Computer → App → Element、单一 MCP 工具以及 ReAct 示例的现有使用方式。

## 机制与选择

日期：2026-09-28。状态：已完成仓库整理，逐项验收见整理记录。本文保留基于提交 da4978b 及随后 READ-001 问题制定的原方案；实际交付与原有失败以整理记录为准，整理不表示这些功能缺陷已经修复。

各阶段单独提交，进入下一阶段前通过对应检查。

## 验证及边界

自动检查以当前已有测试为基线，重点保证协议、绑定、部分观察、full/diff、图片有效期、取消和无重放行为。文档移动不需要操作真实桌面；涉及调用时序或原生控制的拆分则必须做对应效果回归。

少量完整操作链作为核心重构验收：

原件 `cua-programmatic-toolkit:docs/archive/maintenance/2026-09/repository-organization-plan.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d7c98a700d39476c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/archive/maintenance/2026-09/repository-organization-plan.zh-CN.md)

[同月目录](INDEX.md)

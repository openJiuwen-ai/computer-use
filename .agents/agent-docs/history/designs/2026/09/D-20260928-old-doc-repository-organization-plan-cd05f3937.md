---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/repository-organization-plan.zh-CN.md", "document-revision:0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d"]
---

# 仓库整理方案

设计或调查。日期 2026-09-28 采用来源标明的日期。

让维护者能够快速找到一项能力的当前契约、实现位置、回归入口和已知限制。修改读取展示或操作执行时，能够判断影响范围，并保护已经验收过的行为。

按“文档收口 → 测试与构建入口归整 → TypeScript 职责拆分 → 原生后端职责拆分 → 清理重复内容”的顺序实施。保持 Computer → App → Element、单一 MCP 工具以及 ReAct 示例的现有使用方式。

## 机制与选择

日期：2026-09-28。状态：实施中，进度见整理记录。基于提交 da4978b 及随后记录的 READ-001 问题梳理；本文不表示目录迁移或代码重构已经完成。

各阶段单独提交，进入下一阶段前通过对应检查。

## 验证及边界

自动检查以当前已有测试为基线，重点保证协议、绑定、部分观察、full/diff、图片有效期、取消和无重放行为。文档移动不需要操作真实桌面；涉及调用时序或原生控制的拆分则必须做对应效果回归。

少量完整操作链作为核心重构验收：

原件 `cua-programmatic-toolkit:docs/proposals/repository-organization-plan.zh-CN.md`。 版本 `0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d`。 内容摘要 `c1bf96db2225adb3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d/docs/proposals/repository-organization-plan.zh-CN.md)

[同月目录](INDEX.md)

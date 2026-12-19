---
topics: ["verification"]
sources: ["cua-docs:repair-commits-43-validation-20261107.zh-CN.md"]
---

# 历史修复 43 组集成与实机验收

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

历史合入基线为本地 develop 6cdb46d31354ba0205d4d0dbe773ea4a00d36a49，移植起点为 origin/develop 的 7a898f4。前身仓范围为 9afcc2ed..49c85ecd。通过 Git、CSV、机制目录和逐提交账本交叉核对了全部 43 组、229 个原始提交及标题。本轮发现并修复 R37 后，本地 develop 更新到 07804739017ce6ccd18d524c6cecec3804adadf9。复验从 2026-11-07 夜间开始，主机为 macOS 26.6.1（25G76），隔离 VM 为 macOS 26.5.2，均为 arm64。

集成处置。 74 个原提交的行为已按当前机制移植，80 个已有等效实现、保留现行约束或已由新回归替代，64 个没有单独合入，11 个同时包含当前已覆盖的行为和已退出的旧路线。数字按源提交计，合入行为可以只占组合提交的一部分。点击组名可查对应的完整 SHA、原始标题和逐提交理由。

## 验证及边界

历史合入基线为本地 develop 6cdb46d31354ba0205d4d0dbe773ea4a00d36a49，移植起点为 origin/develop 的 7a898f4。前身仓范围为 9afcc2ed..49c85ecd。通过 Git、CSV、机制目录和逐提交账本交叉核对了全部 43 组、229 个原始提交及标题。本轮发现并修复 R37 后，本地 develop 更新到 07804739017ce6ccd18d524c6cecec3804adadf9。

原件 `cua-docs:repair-commits-43-validation-20261107.zh-CN.md`。 内容摘要 `380c43f3127ea4ce`。

[同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/status/repository-cleanup.md", "document-revision:f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452"]
---

# 仓库清理依据

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

本轮只做结构整理，删除需有明确依据。本页记录阶段五的取舍；阶段一至四的迁移、等价检查及原始失败见整理记录。

learning/index.ts 的 type Case 导入 · 删除 · TypeScript noUnusedLocals 报告未使用；仅类型导入，不参与生成的 JavaScript。runner 仍导出 Case，集成测试仍使用它

原件 `cua-programmatic-toolkit:docs/status/repository-cleanup.md`。 版本 `f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452`。 内容摘要 `af3b27e7f3848325`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452/docs/status/repository-cleanup.md)

[同月目录](INDEX.md)

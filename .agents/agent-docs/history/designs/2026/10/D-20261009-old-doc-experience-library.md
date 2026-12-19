---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/experience-library.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 可复用经验代码库设计

设计或调查。日期 2026-10-09 采用Git 提交日期。

状态：完整方案仍为设计提案；只读使用及可选最小生成流程已实现。更新日期：2026-09-22。目标是让 Agent 从实际执行中提取、验证和复用程序，保持现有 Computer → App → Element 及单一 computer_use({ code }) MCP 工具。

当前实现见经验生成接入，其实现说明优先于本文中的未来接口。

## 机制与选择

保留 Computer → App → Element 和现有操作语义，MCP 仍只暴露一个工具。稳定定位提案为 App 增加一个 find(path)，例如 ["文件", "打开文件夹…"]，由后端在已确认范围内逐级解析语义路径；具体 API、内部协议及失效约定见实现方案。不让每个经验包自行用正则重建元素关系。

执行器另增加一个代码库辅助对象 library，职责只有目录、读包和存包，实际执行使用标准动态 import()。

## 验证及边界

src/library/ · 文件存储、目录、read/save、不可变修订、语法检查及库事件；与具体 Agent 无关

src/mcp/runtime.ts · 预置 library；继续复用当前 Computer、执行编号及输出机制

原件 `cua-programmatic-toolkit:docs/proposals/experience-library.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `4b686d56b2e9468e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/proposals/experience-library.zh-CN.md)

[同月目录](INDEX.md)

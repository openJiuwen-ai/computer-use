---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/mvp/computer-use-backends.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 跨平台后端：统一入口，平台分别实现

设计或调查。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

> 历史讨论，不属于当前接口规范。当前交付仅定义 Agent API 与通信 API；后端实现方案暂不纳入设计文档。下面的技术选型与阶段安排保留作讨论记录，不构成当前实现要求。

## 验证及边界

应用标识不统一。 Bundle ID、Windows 应用标识/程序路径、Linux desktop entry/程序路径属于各平台。调用方传入适合当前系统的 selector，不增加“计算器”跨系统别名表。

快捷键含义不统一。 super 表示 macOS Command、Windows Windows 键、Linux Super；ctrl 始终是 Control。全选等任务应使用目标系统的组合键。

原件涉及 1. 最小结构、2. 内部边界、3. 平台实现方向、4. 必须统一的行为、5. 统一接口的边界。

原件 `cua-programmatic-toolkit:docs/archive/designs/mvp/computer-use-backends.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `9282f4dc778bb619`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/mvp/computer-use-backends.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/linux-backend-research.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# [Linux] Linux 后端：开源实现与协议调研

研发或验收记录。日期 2026-10-08 采用来源标明的日期。

日期：2026-10-08。方法：阅读本项目 TypeScript/协议源码、外部项目固定提交及官方协议文档。本文没有 Linux 运行结果；“上游记录”与“本项目建议”分别说明，不把源码存在视为已验收。

落地方案见 Linux 原生后端方案。本地下载的源码和元数据位于忽略目录 .artifacts/linux-backend-research-20261008/，下列固定提交链接是可公开复核的依据。

## 验证及边界

AT-SPI Action · 枚举动作后按 index 执行；名称与描述来自 provider · 不从 role 单独推断可执行性；执行 index 属于原生绑定

EditableText · SetTextContents、InsertText、DeleteText 是不同方法；位置是字符偏移，InsertText 的 length 是 UTF-8 字节计数 · 插入与替换分别实现；与 SDK UTF-16 进行明确转换

原件涉及 1. 来源与适用性、2. Orca：首版直接依赖其 Python 模块、3. CUA：最值得参考的执行机制，也有明确边界、原生 AT-SPI 客户端、X11 输入并非只有一种方式、截图与 Wayland。

原件 `cua-programmatic-toolkit:docs/research/control/linux-backend-research.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `1a1a315869516984`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/research/control/linux-backend-research.zh-CN.md)

[同月目录](INDEX.md)

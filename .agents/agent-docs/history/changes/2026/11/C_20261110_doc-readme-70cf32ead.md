---
topics: ["foreground"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/focus-resolution/port-oracle/README.md"]
---

# 焦点解析的冻结基线对照

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python SDK 源码树为 670551a2f8d2799bdefa641d114563fd3ac493c3。候选源码树为 dc025f3a4e5560b248fdf7996f04979fc3897c0b，基于 d0844f47ffb9f875c7fe61663e2ca7716b85fde0，运行自 focus-resolution.xtt5fqUF/source，使用 macOS arm64 的 CPython 3.11.16。候选扩展及焦点解析源码的 SHA-256 见 candidate-files.sha256。

两版的 125 个场景及 4,440 条有序事件逐字节一致。其中 68 个场景独立调用三个焦点查询，57 个场景走焦点解析阶段。脚本向真实 SDK 查询图提供确定性的替身端口，逐项比较目标、节点与关系查询、补查、预算、事实依赖和重检结果。焦点阶段覆盖现成路线、独立对象编辑、精确键盘编辑、整值替换，以及按成员、弹窗、布局祖先依次证明接收者的逻辑。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/focus-resolution/port-oracle/README.md`。 内容摘要 `8c404582da9733e7`。

[同月目录](INDEX.md)

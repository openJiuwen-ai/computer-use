---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/standalone-combo-acceptance.zh-CN.md", "document-revision:cfc8c6aba90991281a94a0f210723bdb868b5a5f"]
---

# 组合框自身作为编辑器：修复与验收

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 后续更新（2026-09-28）：表单编辑生命周期验收发现未聚焦 AX 写值不能保证更新应用数据模型。当前实现先准备编辑器并走正常输入，原生替换只保留为已准备控件的受限后备；下文记录当时的方案和试验，不代表当前优先顺序。

2026-09-27。补齐一种通用 AX 结构：组合框本身暴露文本，子节点只有下拉按钮，没有独立的文本输入节点。模型继续调用 Element.typeText()、paste() 和 pressKey()，不需要理解编辑器的系统实现。

原件 `cua-programmatic-toolkit:docs/standalone-combo-acceptance.zh-CN.md`。 版本 `cfc8c6aba90991281a94a0f210723bdb868b5a5f`。 内容摘要 `05b7308feeef9261`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/cfc8c6aba90991281a94a0f210723bdb868b5a5f/docs/standalone-combo-acceptance.zh-CN.md)

[同月目录](INDEX.md)

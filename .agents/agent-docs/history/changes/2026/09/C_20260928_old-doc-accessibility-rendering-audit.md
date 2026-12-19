---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/accessibility-rendering-audit.zh-CN.md", "document-revision:0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d"]
---

# 无障碍树关系展示检查（2026-09-17）

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

本次检查覆盖 macOS 原生节点采集、标签关联、树压缩和 TypeScript diff。起点是 Wi‑Fi 页面中标签与开关分离、无名称 container 被删除的问题；这两项已在前两轮修改。本轮检查发现并修复了其他会丢失关系或状态的路径，不增加模型 API。

## 机制与选择

行/按钮内的混合容器被拆开 · 标签合并早于最终容器保留；混合组中的文字被拼到外层动作名称，组内控件被提升 · 仅吸收整棵纯标签子树；文字与独立控件混合的容器保留

表格、多列表项失去列边界 · AXRow 统一合并文字，cell/column 被当作布局包装；空 cell 也可能消失 · table 内的 row/cell/column 保留；具有多个直接 cell 的 outline row 保留各列。单列侧栏标签仍可合并

## 验证及边界

展示采用原生提供的关系，不按邻近位置把标题变成容器父节点，也不为原生未分组的网络项虚构容器。

cell 节点存在但没有值，不等于值为空；保留行列结构不等于补齐表头映射、合并单元格范围或整个文档的数据模型。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/accessibility-rendering-audit.zh-CN.md`。 版本 `0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d`。 内容摘要 `2ab7c3ef3cbcc010`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d/docs/archive/acceptance/accessibility-rendering-audit.zh-CN.md)

[同月目录](INDEX.md)

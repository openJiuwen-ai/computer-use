---
topics: ["window-observation"]
relations:
  verifies: ["I_20261208_0456_cua-0434-d15-055-cura-material-edit-commit"]
sources: ["cua_issues:issues/CUA-0434/verification.md"]
---

# [macOS] Cura 材料重量字段 AXValue 读回已更新但离开后恢复旧值 · 复验

CUA-0434 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，Cura 5.6.0 arm64，同一原操作。

原字段有可写 AXValue、可写焦点和可读的当前选区。直接写值会改变一时的显示以及派生数值，却绕过编辑过程。独立的原生探针确认同一控件实际获得键盘焦点，⌘A 后选区覆盖全部内容。

对能独立确认原文本接收者和当前选区的字段，候选优先走一次后台编辑准备，加一次原对象定向键盘替换。仍使用已有选区、同一接收者和按键检查。准备阶段不能完成时保留原可用的值写入候选。

来源 `cua_issues:issues/CUA-0434/verification.md`。

[复验对象 · \[macOS\] Cura 材料重量字段 AXValue 读回已更新但离开后恢复旧值](I_20261208_0456_cua-0434-d15-055-cura-material-edit-commit.md) · [同月目录](INDEX.md)

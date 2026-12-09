---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/select-all-whole-field-audit.zh-CN.md"]
---

# 全字段替换与 Cmd+A 的跨案例抽查

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

从 112 份归档日志的语法扫描得到 61 条同一次工具调用中、相同 Python 接收表达式的 Cmd+A 与后续 type_text，涉及 17 个原任务。该扫描用于定位候选。它包含未运行的分支，窗口对象的接收表达式也不能证明实际文本接收者相同。本次按下表抽查，不估计总体可替换比例。

PrusaSlicer D15-076 e10–12 · 已聚焦 Save As 的 Element213 / AXTextField t210。旧值 mesh.gcode 初始选择 [0,4)，点击后 [10,10)，定向 Cmd+A 后仍为 [10,10)。默认插入追加。单次 replace=True 的 AX 范围和实际内容回读成功。 · 明确符合完整单行字段意图。目标已在前一工具响应交付，可省去点击与快捷键。从原 basename 选择直接替换仍可做匹配确认。 详证

## 验证及边界

可以增加一条与应用无关的说明：“要把已识别的可编辑单行字段设为完整指定值，使用 element.type_text(text, replace=True)；要在光标或当前选区插入时，使用默认的 type_text(text)。”现有 MCP 指引已列出 replace 形式，本次证据支持明确其使用条件。窗口级命令、选中界面对象、多行文档、缺少精确字段，以及需要单独提交的结构化编辑继续按原操作表达。 现有指引

验证时先让模型收到同一新鲜原生控件和已交付字段，再比较两个匹配的单行初态，例如 Prusa 只选中 basename 的 Save 字段及 QGIS 有已知旧值的搜索框。保存每臂实际 Python 请求、精确原生身份、原值、选区、派发次数、最终全字段值和关闭或提交事实。新版模型指引的判据是主动选择单次 Element.type_text(replace=True)，并在原字段得到精确内容。再给只报告窗口焦点的内联编辑、结构化时码，以及有意执行快捷键或多行粘贴的对照，确认模型仍保留这些操作。

原件涉及 指引与验证。

原件 `cua-docs:evidence/replay-200-20261108/catalog/select-all-whole-field-audit.zh-CN.md`。 内容摘要 `85a42e5d713cff15`。

[同月目录](INDEX.md)

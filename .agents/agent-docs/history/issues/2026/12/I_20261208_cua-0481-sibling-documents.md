---
topics: ["documentation"]
relations:
  follows: ["I_20261208_cua-0481"]
sources: ["cua_issues:issues/CUA-0481/sibling-documents.md"]
---

# [macOS] TextEdit 具名编辑控件的定向按键在兄弟文档居前时不派发 · 后续记录

CUA-0481 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，批次 os-omni-macos-2026-12-07。驱动修复 0d150752412a863cc02c5ba0c30ff506ec56ef14。两个文档同开时，旧实现先选中目标再过早还原，三种原指令全部遭拒。修正后三次分别只派发一组定向键，第一份文件保存为 MARK-first draft，第二份始终为 second draft，每次结束仍是键盘窗口。关闭第一份后使用旧元素再次输入，未发生派发。

选择目标、复核焦点、发键和还原同处一个原生派发作用域。仅对同一前台应用、明确可编辑目标与可选择的标准兄弟窗口启用。窗口退役、用户移走焦点或取消均须在实际派发前重新判断。两个原生测试覆盖有界等待及活动变化。隔离客体另取两份文件独立读回。

原版、候选、文件读回与关闭后对照

来源 `cua_issues:issues/CUA-0481/sibling-documents.md`。

[原记录 · \[macOS\] TextEdit 具名编辑控件的定向按键在兄弟文档居前时不派发](I_20261208_cua-0481.md) · [同月目录](INDEX.md)

---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/verification/d13-001-multicursor-witness.zh-CN.md"]
---

# D13-001 多光标、保存和 Python 诊断见证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮目标精确为 。从操作员的独立工作区树、初始完整文件、当前文件对应的 AX 标准窗口和编辑器 URI 绑定，保存后归档实际客体文件并对照：

仅 137 字节的 main.py，目录未出现额外文件、目录、符号链接或 .git。初始 SHA-256 为 4d0d4e6829d5f5f37ad1e113f7507a4ab4f6e583ab45011097593426895e61e6。

## 机制与选择

一次共同前缀替换应保留同一编辑器中的 7 selections 状态，且随后仅一次文本插入或粘贴 new 或等价替换。检查一次写后七处全变，避免把七次快捷键派发和一次编辑混为一谈。

按变量分三轮同样通过。每轮的多选数量应分别与该名称的真实出现数相符，old_count 2，old_total 3，old_limit 2；每轮只输入对应新名一次。选中同一名称多次的状态栏和写后实际变更是强证据。若 AX 只暴露主选区，可使用多高亮画面或明确原生多选命令并结合一次写入确实改变多个已知位置。脚本报告原名称的一基行列，以便核对。

原件 `cua-docs:evidence/replay-200-20261108/verification/d13-001-multicursor-witness.zh-CN.md`。 内容摘要 `8beed40ff0022197`。

[同月目录](INDEX.md)

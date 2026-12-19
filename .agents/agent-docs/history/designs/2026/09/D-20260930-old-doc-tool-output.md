---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/architecture/tool-output.md", "document-revision:5697d0b27424371373f5314eb13004e01a7ada2a"]
---

# 工具返回展示

设计或调查。日期 2026-09-30 采用Git 提交日期。

目标：在保留操作对象、独有内容、状态、关系和未知信息的前提下，使模型能直接理解当前界面和每次操作的结果。展示层读取原始观察和回执，不选择输入策略、不重放动作、不修改原生对象。

上例是格式说明；真实树使用 tab 缩进。Observation 是后端此次采集的原有标识，不增加原生协议字段，也不宣称树与截图原子同步。Document 的已知 URI 和 unknown 均保留。多窗口目录及关系继续报告当前窗口、模态归属、阻塞和未知关系；菜单报告仅省略已在窗口头部或目录出现的标题，不能根据主窗口或焦点报告推断菜单一定执行在该窗口。

原件涉及 动作回执、文本快照与图片。

原件 `cua-programmatic-toolkit:docs/architecture/tool-output.md`。 版本 `5697d0b27424371373f5314eb13004e01a7ada2a`。 内容摘要 `d43e1232bd1904ca`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5697d0b27424371373f5314eb13004e01a7ada2a/docs/architecture/tool-output.md)

[同月目录](INDEX.md)

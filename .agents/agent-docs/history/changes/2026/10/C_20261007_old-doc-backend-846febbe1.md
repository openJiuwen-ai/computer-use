---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/windows-backend.zh-CN.md", "document-revision:bbb8718e09fab28de008577a634adc79e294d014"]
---

# [Windows] Windows 后端：开源实现分析与路线

研发或验收记录。日期 2026-10-07 采用来源标明的日期。

2026-10-07，实施前阅读以下上游源码与原始文档；实现自行编写，不复制上游代码。

pywinauto uia_controls.py · set_edit_text 使用 ValuePattern.SetValue，指定片段时组合整值后写入 · 仅用于显式全文替换；不以它冒充光标插入。普通 Edit 可用 EM_REPLACESEL 保留原生选区语义

原件 `cua-programmatic-toolkit:docs/research/windows-backend.zh-CN.md`。 版本 `bbb8718e09fab28de008577a634adc79e294d014`。 内容摘要 `7ee5833980d5eaf6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bbb8718e09fab28de008577a634adc79e294d014/docs/research/windows-backend.zh-CN.md)

[同月目录](INDEX.md)

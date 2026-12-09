---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/input-control-click-acceptance.zh-CN.md", "document-revision:d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a"]
---

# 输入控件的点击与文字准备（2026-09-27）

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

Finder 跨应用任务中，模型单击文件名的 text field 元素。文件已经选中，但后端要求它取得文字输入焦点，因此返回 input focus could not be confirmed。这不是定位错了，也不是 Finder 特例：普通 AppKit NSTableView 中的可编辑 NSTextField 标签同样会先选中行，只有进入编辑后才成为文字接收者。

旧逻辑将所有输入角色的点击交给 prepareInput，把“点击这个对象”与“在这个对象内输入”使用了同一个成功条件。已有文本区的鼠标路线只覆盖部分情况。

## 验证及边界

自建普通 AppKit 表格，基线复现“Beta 已选中、未开始编辑、却返回焦点错误”。未覆写原生 AX 聚焦或伪造成功。

修改后同一单击返回 dispatched，原生选中行为仍是 Beta、编辑开始次数为 0，Alpha、Beta 和另一个输入框的文字不变。

原件 `cua-programmatic-toolkit:docs/input-control-click-acceptance.zh-CN.md`。 版本 `d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a`。 内容摘要 `cf760159865abe74`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/d3c5cb1306657c0f8ee7034fb0f4582e6ff1af0a/docs/input-control-click-acceptance.zh-CN.md)

[同月目录](INDEX.md)

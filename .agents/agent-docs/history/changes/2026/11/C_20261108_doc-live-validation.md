---
topics: ["foreground", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d03-069-focused-file-panel/live-validation.zh-CN.md"]
---

# [macOS] macOS 焦点列优先展开的实机验证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原假设是按原生顺序向下展开即可优先交付操作所需内容。Zotero 和 Shotcut 文件选择器都显示目标已选中，但多个完整读取先花掉预算在窗口可见区域以外的列，缺少选中文件。焦点补采已知准确同窗 AXList，但旧实现只返回列表对象，未优先展开其实际父链和子项。

fe0b1b0 复用已确认的焦点列表路径。每一步仍须原父节点的真实正向 AXChildren 页面确认同一个已登记子对象。只调整这条路径的展开优先级，继续使用同一个时间、节点和深度预算，保留原关系顺序、分页和错误信息。焦点不在已验证窗口、缺少正向关系或关系失效时不使用该路径。原生输入路由与检查未改。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d03-069-focused-file-panel/live-validation.zh-CN.md`。 内容摘要 `1b27989aa9d66d82`。

[同月目录](INDEX.md)

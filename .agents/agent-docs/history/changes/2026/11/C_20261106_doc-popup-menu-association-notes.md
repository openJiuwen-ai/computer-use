---
topics: ["window-observation"]
sources: ["cua-docs:evidence/multi-window-popup-ga-20261106/popup-menu-association-notes.md"]
---

# 控件菜单物理关联与原始鼠标准备修正

研发或验收记录。日期 2026-11-06 采用来源标明的日期。

2026-11-06。子代理 menu_surface_association；本节为机制测试记录，不代替主代理真实 UI 链。产品改动在 multi-window-popup-ga 工作树，未提交。

原假设：可见 AXMenu 都能从 AXMenuBar 找到。普通 NSPopUpButton 的菜单实际挂在文档控件上；该假设让实际物理 popup 的 menu 属性为空。原捕获坐标后续因此按普通视觉窗口要求激活，准备反而收起目标。另一独立假设是所有后台定向接收者都必须新做焦点准备；已经在跟踪的、精确匹配的菜单接收者不需要该准备。

原件涉及 真实链揭示的 AX owning ID 修正。

原件 `cua-docs:evidence/multi-window-popup-ga-20261106/popup-menu-association-notes.md`。 内容摘要 `3b54c10427a7d61d`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/subtree-membership-acceptance.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 子树窗口归属冲突的读取验收（2026-09-27）

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

OSWorld 第 8 题在 LibreOffice [网络地址] 的下划线列表中返回了可见容器，但 element(ref).read() 报 element moved to another window。再次通过 SDK 复现，并只读采集原始 AX：浮窗的 AXChildren 包含该容器，容器的 AXParent、AXWindow 和 AXTopLevelUIElement 却指向 Character 对话框。部分窗口包装节点还报告零尺寸。没有真实移动，反向归属属性与正向子树矛盾。

此前只读探查也把反向归属冲突直接当成失效引用。结果是模型可以看到节点，却无法继续检查它；这不必要地降低了不规范提供者上的可用性。

## 验证及边界

SubtreeProbe 增加与业务软件无关的故障提供者：控件出现在第一窗口的 AXChildren 内，却反向声称属于第二窗口。

旧版复现同一只读拒绝：.artifacts/subtree-1790488684845/。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/subtree-membership-acceptance.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `98c532e584987142`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/archive/acceptance/subtree-membership-acceptance.zh-CN.md)

[同月目录](INDEX.md)

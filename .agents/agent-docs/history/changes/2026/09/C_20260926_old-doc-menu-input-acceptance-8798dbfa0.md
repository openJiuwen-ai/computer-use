---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/menu-input-acceptance.zh-CN.md", "document-revision:f96c18c96ffe55f519aebb3bb655354c2a08324a"]
---

# 菜单选择与键盘输入验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

2026-09-26。OSWorld 第 8 题要求给 Impress 正文加下划线，再将整页文字设为 Dark Red 2。此修复解决其中一个已复现的输入机制问题；不表示第 8 题或全部 OSWorld 任务已通过。

修复前一轮 Agent 共调用 45 次工具。颜色面板中，色块原生类型为 AXMenuItem，直接父节点为 AXMenu；父菜单公开可写 AXSelectedChildren 和 AXFocused。选择色块后，它自身报告 AXFocused=true，但应用全局焦点仍指向 Automatic 按钮。旧版对色块调用 pressKey，只尝试准备该色块本身，不能建立真正的键盘响应链；随后向 App 发 Return 则可能作用于 Automatic，面板虽然关闭，父控件的颜色没有改变。

原件涉及 失败原因、后端实现、原生对照、LibreOffice 实测、复现和轨迹。

原件 `cua-programmatic-toolkit:docs/menu-input-acceptance.zh-CN.md`。 版本 `f96c18c96ffe55f519aebb3bb655354c2a08324a`。 内容摘要 `7881ed94f32a84a5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f96c18c96ffe55f519aebb3bb655354c2a08324a/docs/menu-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)

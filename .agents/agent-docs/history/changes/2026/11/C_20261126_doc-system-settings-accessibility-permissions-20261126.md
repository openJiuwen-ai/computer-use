---
topics: ["build-runtime"]
sources: ["cua-docs:geo-a11y-compress/system-settings-accessibility-permissions-20261126.zh-CN.md"]
---

# 系统设置「隐私与安全性 → 辅助功能」实读复核

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

视口没有主导展示顺序 · 右侧截图的 13 个完整可见项对应正文最后 13 个开关。正文先给出 11 个位于它们之前的授权项。首帧有 6 个原生开关返回零大小。末尾有多行裁剪编号和 More in captured details. · 模型不能从最前面的正文判断当前屏幕里能直接点哪个。宜将可靠可见行作为主要内容，把部分可见、仅 AX 可见或位置未知的成员分别表述，仍保留它们的元素入口

导航外壳和焦点重复 · 整份首读有 30 行仅为带编号的 单元格 (reports focus)，10 行仅为带编号的 container，6 个相同的 Outline level 1: 标题。两栏表头已经概括了单元格共同的焦点报告。原生帧中 64 个 AXCell 的 AXFocused 值均为 true · 逐项呈现此字段无助于定位唯一的键盘接收者。侧栏选中项和页面标题很重要，共享焦点状态、匿名分组、滚动条内部箭头可以降低展示优先级

## 验证及边界

授权列表 · AXOutline 有成员行。默认帧没有给出容器的 settable.AXSelectedRows · AXUIElementIsAttributeSettable(list, AXSelectedRows) 为 true，且 GIMP 的行确在 AXRows 集合中

行主体 · 24 个 AXRow 均报告 AXSelected=false；各自的原生动作名只有 AXShowDefaultUI 和 AXShowAlternateUI；GIMP 行无 AXTitle、AXDescription 或 AXHasPopup · 460 × 40；行的 AXSelected 可写，未选中。与行同大的 AXCell 的 AXSelected 不可写，动作目录为空

原件涉及 看见了什么，读到了什么、具体问题、为什么值得作为单独的回归样本、补充归因：行选择、行右键和授权开关、原生对象和证据所在位置、哪一层丢了什么。

原件 `cua-docs:geo-a11y-compress/system-settings-accessibility-permissions-20261126.zh-CN.md`。 内容摘要 `7cf70e938aa30678`。

[同月目录](INDEX.md)

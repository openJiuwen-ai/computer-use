---
topics: ["input-routing", "performance"]
sources: ["cua-programmatic-toolkit:docs/element-input-performance-acceptance.zh-CN.md", "document-revision:f4de6d541e1285548b7f3c68cbeddabfb1ac6c65"]
---

# 元素输入的上下文记录与选区准备

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27。针对 OSWorld 第 9 题图表向导中 Element.typeText 的 30 秒超时，使用已有结果的独立副本复现。没有增加超时、修改每字符事件、自动重放输入或按应用名称分支。测试期间以 caffeinate 保持唤醒。

Driver 把 expectKeyboardContext(ref) 和“可能已产生效果”的标记放在同一个 onAction 回调中。这个回调在准备焦点、选区和每个字符发送前都会运行。记录键盘上下文需要解析控件、父容器、窗口及可能的集合编辑区域；之前每个字符都重新做一遍。

原件涉及 每次操作记录一次输入意图、复现与效果、等待选区恢复，再发送请求的输入。

原件 `cua-programmatic-toolkit:docs/element-input-performance-acceptance.zh-CN.md`。 版本 `f4de6d541e1285548b7f3c68cbeddabfb1ac6c65`。 内容摘要 `35cb020253879afc`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f4de6d541e1285548b7f3c68cbeddabfb1ac6c65/docs/element-input-performance-acceptance.zh-CN.md)

[同月目录](INDEX.md)

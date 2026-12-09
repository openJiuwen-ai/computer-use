---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/related-read-followup.zh-CN.md"]
---

# P011 后续观察的原窗口采集

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 候选 37deb74 的第 3 次 MCP 调用确实针对自有 Trash 元素执行一次 AXShowMenu。原生请求 33 返回 -25204，派发未知、输入清理完成。后续采集没有请求原 Trash Window 0 的 AX 根。Window 23 的独立截图请求 52 获得 445×319 的原生采集回执，公开结果只返回 Window 22 的无可用内容画面。公开结果没有可操作 Put Back 引用或菜单提示。该轮无法判定 P011 候选在同一作用域的交付。 候选公开回执 候选原生日志

20 · 上一 MCP 调用的最后一个目录确认原 Trash Window 0，未枚举 Window 21 和 22 · WriteWithObservation 入口用这份目录建立 RelatedRead.known_windows

## 验证及边界

将候选请求 20、29、36 的窗口身份、父关系、目录观察 ID 和焦点提炼成小 fixture，复用请求 33 的未知 AX 调用事实。旧逻辑应精确复现请求 39 读 Window 22 且原 0 未进入采集计划。候选修复应仅复用已返回的请求 29，先尝试原 0 的精确 AX 树，仍报告 23 新发现。构造派发后缓存提前含 23 的反例，证明不以缓存改写派发前差分。

加上同槽不同实例或 surface、已退役 session、无原窗口 AX 根、已有其他真正新窗、原窗采集耗尽预算及正常打开的对照。断言未知 AX 的原窗尝试上限为一次。无需新增派发前目录请求，也没有第二次 AXShowMenu。原窗口可用而新窗出现时应保留原窗口树的独立机会，同时在有预算时保留新窗的后续采集。

原件涉及 复现与归因、改造设计、最小回归与实机验收。

原件 `cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/related-read-followup.zh-CN.md`。 内容摘要 `a90fc0c644f4d8cb`。

[同月目录](INDEX.md)

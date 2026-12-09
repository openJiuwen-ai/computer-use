---
topics: ["build-runtime", "verification", "documentation"]
sources: ["cua-docs:repair-commits-r39-revalidation-20261107.zh-CN.md"]
---

# [macOS] 历史修复复审 · macOS 文档引用与启动边界

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

2026-11-07。承接第三批复审。本轮对照的是前身 94661399 的原设置页引用问题，以及 R40 精确应用启动和发现。源 Git、CSV 和逐提交账本中的 229 个 SHA 与标题一致。

原搜索框输入「代理」一次成功时，Firefox 159.0 会更新设置页位置。基线随即因最近 WebArea 的 AXURL 变化退休搜索框引用。独立 AX 客户端持有原搜索框、WebArea 和窗口，直接读回确认旧对象与现对象分别相等且都仍可用。真正重载时，旧搜索框和 WebArea 返回 invalidUIElement 并报告销毁。其 DOM 标识能在新文档重现，当前 AXDocument 返回无值，跨进程 AXURL 也无法还原字面 # 与 %23 的区别。基线 AX 对照

原件 `cua-docs:repair-commits-r39-revalidation-20261107.zh-CN.md`。 内容摘要 `700d3b09c44790f5`。

[同月目录](INDEX.md)

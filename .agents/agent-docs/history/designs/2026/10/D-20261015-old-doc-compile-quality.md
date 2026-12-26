---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/proposals/compile-quality.zh-CN.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# Compile 效果与泛化验证

设计或调查。日期 2026-10-15 采用Git 提交日期。

2026-10-07 复核旧 Compile 日志：格式经验单次调用返回约 50.8 万字符，排序约 67.1 万字符，分别占整轮工具文字的约 62% 和 69%。排序复用直到第 23/24 次工具才运行经验。函数内部仍扫描多份文档、反复读取完整树；一次高层调用并不等于低 token 或少底层调用。

第一项改进为明确的经验执行边界 loadPackage(entryURL)。它使用同一份已发布代码和当前 Computer，内部校验与原生命令照常运行；完整观察留在日志，只呈现调用摘要、紧凑动作回执、被捕获的错误与最后观察。旧观察不推进 diff 基线，截图未呈现不能用于坐标输入。它不修改 Swift 或应用行为。接口见经验包。

## 验证及边界

后续只读定位与单次聚焦对照确认：同一验证窗口中，两次语义查询能读取空搜索框，输入准备却因父链变化停止；稍后的数字引用和语义查询均成功聚焦。它们发生在不同界面状态，不能据此断言数字定位更可靠，或认为重新读取已修复问题。独立复核将这些调用与模型验收分开记账；配置和项目均保持。

首版原生双窗口对照也未能隔离机制。基线实际替换了目标文字，但 API 返回 AXSelectedText 错误；匿名容器重挂保留了目标 NSObject、窗口和位置，却同时丢失内部编辑器，某个路径 AX 对象变为不可读。现有诊断不能确定失效的就是目标对象，初始 A-key 条件也没有建立。因此不放宽父链或目标身份保护，不把该对照计为后端修复通过。见原生对照复核。下一版仅改变预装容器是否出现在 AX 树中，并独立测量旧 AX 对象连续性，以区分布局层级变化和目标失效。

原件 `cua-programmatic-toolkit:docs/proposals/compile-quality.zh-CN.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `dd892017088edfa6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/proposals/compile-quality.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/proposals/windows-narrator-reading-alignment.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Windows] Windows 读取：对齐讲述人阅读逻辑的差距与实施方案

设计或调查。日期 2026-10-16 采用来源标明的日期。

2026-10-16。状态：第一阶段 P0（A／B／C）、第二阶段 P1（D／E／F）及第三阶段 P1（G／H 首期）已实施，P2 待实验。方案依据为 Windows／公共 Python 源码、讲述人研究、三个子代理使用 REA 的函数逆向、最小合成事实，以及历史真实应用事实的离线回放。方案形成时未连接桌面或修改生产代码；后续实现见正文来源与阅读组织验收及正文位置与阅读语义验收。

目标是让一次观察更清楚地表达当前窗口的正文、控件、状态和阅读顺序，保留可执行引用、原始事实及未知／截断。界面继续使用 Computer → App → Element。

## 验证及边界

同事实回放 · 冻结样本和最小反例 · 已采集事实与引用覆盖完整；重复减少有来源，异常和截断可见

原生阅读夹具 · Edit／RichEdit／WebView／Qt、Raw-only 内容、多列结构和嵌入对象 · 正文、状态和已确证顺序正确；范围与动作身份不变

原件 `cua-programmatic-toolkit:docs/proposals/windows-narrator-reading-alignment.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `f7637a845cd194f6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/windows-narrator-reading-alignment.zh-CN.md)

[同月目录](INDEX.md)

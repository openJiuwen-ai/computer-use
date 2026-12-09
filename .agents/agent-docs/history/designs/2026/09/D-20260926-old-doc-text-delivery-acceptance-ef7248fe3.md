---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/text-delivery-acceptance.zh-CN.md", "document-revision:90889b8eb3c5a8d503fdacd17511e0c3f1a0413a"]
---

# [macOS] macOS 文字交付：复现、候选方案与验收边界

设计或调查。日期 2026-09-26 采用来源标明的日期。

后续进展：已采用“接收者检查位于 key-down 与 key-up 之间”的逐字符实现，在同一旧 Writer 进程复测短串和单字符交付。此前失败记录、未采用候选和全部任务状态不被覆盖；实现、对照及限制见 Unicode 输入验收。

2026-09-26。本轮从 OSWorld 第10题 Writer 表格输入失败出发，区分实际文字交付、无障碍展示、观察性能和错误提示。已确认真实文字缺尾及跨单元格残留；尚未完成根因修复。 15ms 按键间隔候选再次失败，没有合入生产输入实现；集合观察调度候选没有改善现场结果，也已决定撤掉。保留的改动是滚动失败时根据桌面模式给出可行的下一步提示。

## 验证及边界

同日后续以原件字节一致的新副本，在新的 Writer/Calc 进程中预打开两份文件、Calc 初始视口可见 A:L 时，运行生产版本 ReAct：ta[已省略凭据] 自然完成58次调用。未采用15ms候选或已撤回的集合观察调度。本轮通过Find导航、原生插表对话框及逐格Element输入完成2×12表，保存为原DOCX。源表仍字节相同；六项内容／结构检查通过，根代理随后Reload也看到完整表格。全部58次调用、11张不同PNG及后置两张PNG均另行审查。

本轮输入没有出现旧mode/los尾字串格；Tab触发的正常首字母大写通过临时关闭AutoCorrect并重写解决，设置在结束前恢复。保存的原31个正文段落及逐字直接格式保持，原页面尺寸与边距保持；全局样式和编号等序列化差异仍记录，未声明全部非目标格式严格不变。Agent期间指针48次变化来源未知，前台／修饰键／剪贴板保持；后置Reload四项采样保持，不能混成全程四项均不变。

原件 `cua-programmatic-toolkit:docs/text-delivery-acceptance.zh-CN.md`。 版本 `90889b8eb3c5a8d503fdacd17511e0c3f1a0413a`。 内容摘要 `cb92f2448a453131`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/90889b8eb3c5a8d503fdacd17511e0c3f1a0413a/docs/text-delivery-acceptance.zh-CN.md)

[同月目录](INDEX.md)

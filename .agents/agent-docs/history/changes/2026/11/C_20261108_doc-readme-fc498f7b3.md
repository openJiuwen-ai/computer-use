---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/app-lifetime-fix/README.zh-CN.md"]
---

# D01-001 原应用结束后的新建文本选择器

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

基线 07804739017ce6ccd18d524c6cecec3804adadf9，隔离候选 28376a42738629508db05b8ff935a752259c14a7。实机原故障由 D01-001 当轮执行发现。此处记录候选实现与离线验证，候选实机验收需由独立执行者继续。

原调用关闭 Window 0 后，窗口目录复查记录两个确切窗口寿命结束。对原应用查询 App 内容根时，驱动诊断记录 PID 1404 的 failedCheck=isTerminated，返回的通用错误仅描述进程退出或变化。随后 list_apps() 只列出已安装的 System Settings，旧对象和再次使用同名字符串构造的 App 均指向原运行实例，均收到 stale。以刚交付的数值编号构造 App 后成功再次打开，旧设置从新实例读回仍为 Always。

原件 `cua-docs:evidence/replay-200-20261108/app-lifetime-fix/README.zh-CN.md`。 内容摘要 `c98b7fdc52187036`。

[同月目录](INDEX.md)

---
topics: ["target-binding"]
sources: ["cua-programmatic-toolkit:docs/process-identity-diagnostics.zh-CN.md", "document-revision:81cb608029e8bbf772f43e656cd281e2d37acfc1"]
---

# 进程身份失败诊断

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

2026-09-24。最小 AppKit 菜单控件首次启动时，读取成功后普通点击被拒绝为“进程已退出或变化”，但清理阶段该 PID 仍存活。这只能证明需要区分失败条件，不能据此删除身份保护。

BackgroundTarget.validate() 保持原有接受条件和短路顺序，仅在失败时记录本次实际参与判断的值：进程终止状态、当前进程对象是否存在及相等、启动时间、内核进程身份和已确认的所有者。尚未执行的检查写为 not evaluated。底层读取失败同时保存系统调用返回值和当时的 errno；不以再次读取的结果覆盖瞬时失败。给模型的错误与重试语义不变。

原件 `cua-programmatic-toolkit:docs/process-identity-diagnostics.zh-CN.md`。 版本 `81cb608029e8bbf772f43e656cd281e2d37acfc1`。 内容摘要 `209419ac96958798`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/81cb608029e8bbf772f43e656cd281e2d37acfc1/docs/process-identity-diagnostics.zh-CN.md)

[同月目录](INDEX.md)

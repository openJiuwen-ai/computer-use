---
topics: ["input-routing", "agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-032-pointer-obstruction-current/live-0d3/live-worker01-002/CLOSEOUT.zh-CN.md"]
---

# Worker01 定向点击实机阶段结果

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

首次启动的目标窗两个候选点都被既有 CoreServicesUIAgent 表面截获。应用内 AX 仍返回目标主窗，SLS 和系统 AX 分别确认外部 CG 10353、10674，两个点均未发送输入。 首次实机归档

第二次只在准备阶段将自有目标窗移到 (100,253,520,342)，两版随后在同一目标窗 PID 66742、CG 11097 的屏幕点 (230,390) 各成功派发一对左键 down/up，实际接收者匹配。浮层进程在启动校验时报 Exact target process, executable and root window unproved 并退出，覆盖组均未派发。原日志只能定位到这组联合判断。六条对照目前完成两条。 独立结果 · 第二次实机归档 · 浮层崩溃记录

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-032-pointer-obstruction-current/live-0d3/live-worker01-002/CLOSEOUT.zh-CN.md`。 内容摘要 `ca0d3fa9a91637ac`。

[同月目录](INDEX.md)

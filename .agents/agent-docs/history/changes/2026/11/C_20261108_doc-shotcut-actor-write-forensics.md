---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-060/attempt-001/evidence/shotcut-actor-write-forensics.zh-CN.md"]
---

# D12-060 Shotcut 真实回放的搜索与数值写入

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一 Worker01 私有 Shotcut 26.2.26，PID 31170，主窗 CG9758。回放固定 SDK 77d7485 和签名驱动 2168d4a5。起点是已导入同一 12 秒素材的独立工程，滤镜为空。本文以 MCP 返回的 executionId 记作 eN。宿主模型日志中的调用序号包含入场和策略拒绝，因此不能直接当作 eN。截图坐标使用各工具回包中 Window 0 的 1270×716 图像坐标。 运行与版本 · 私有初态 · 逐条原始模型日志

前三次回放拒绝 · 首次调用企图直接访问宿主文件系统。第三次按应用名列窗口。第八次把元素操作放进含 type(ex) 的异常处理代码块。三个回包均明示 Code execution: not started 和 Effect: none。 · 属于回放夹具的应用入场和 AST 执行范围。第八次拒绝点为第 6 行的间接调用，未执行那个元素写入。

## 验证及边界

e21–e31 的 33 次原生 execute 均记录 dispatch=dispatched, confirmation=unavailable，原生请求日志的 execute 时长合计 11.538 秒。同期 69 次 inspect:nodes 合计 20.106 秒，134 次 inspect:surfaces 合计 5.801 秒，24 次 capture 合计 5.452 秒。它们包含不同观察和校验阶段，累计数字不能直接折算成一项优化的可节省时间。

最终独立验收全部通过。重开的实际工程显示同一素材链保存了增益 6 dB、阈值 −18 dB 和压缩比 3，实际成片可完整解码，响度从 −21.8 提升到 −16.3 LUFS，时长 12.01 秒，H.264 High。自有主窗与其原生 Save/Go-to 接收者之外没有操作，原素材身份与摘要不变。正式结果证明真实任务完成，仍需对上述观察交付优化分别做单点和原操作链验收。 正式判据 · 独立验收详情

原件涉及 重试发生在哪一层、写后观察与可节省的调用、可复用的窄修正与验收、原生归档核对、图像确切采样时点、搜索框的原生身份与空间证据。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-060/attempt-001/evidence/shotcut-actor-write-forensics.zh-CN.md`。 内容摘要 `fa735f74bfb97351`。

[同月目录](INDEX.md)

---
topics: ["input-routing", "agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/mcp-global-input-ceiling/implementation-verification.zh-CN.md"]
---

# MCP worker 输入上限修复的源码与回归证据

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D16-010 的 actor e1 直接构造了 c = Computer()。e25/e28/e30 用 c.read() 观察桌面，e27/e29/e30 却通过预加载的 computer.point() 寻找坐标。两个会话各自维护交付图像，因此这些坐标错误不能用来判断 SDK 是否缺失桌面截图映射。D11 的显式直接全局调用属于单独的行为判定。 真实 attempt-002 会话边界证据

源码中的独立缺陷是，旧 worker 把 --no-allow-global-input 仅传给预加载实例的工厂。新建 Computer() 仍会以 true 初始化 SDK 路线策略和原生握手。精确 2773198 上，真实 ExecutionSession 进程测试在限制模式观察到以下结果。每格依次是 SDK 策略、原生连接拟发送的握手值，测试未派发桌面事件。

原件 `cua-docs:evidence/replay-200-20261108/catalog/mcp-global-input-ceiling/implementation-verification.zh-CN.md`。 内容摘要 `935ed0e97a23c1d6`。

[同月目录](INDEX.md)

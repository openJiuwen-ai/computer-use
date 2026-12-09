---
topics: ["agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/MCP-WORKER-02-cancel-during-send-drain.md"]
---

# MCP-WORKER-02：代码已写入后取消 drain 未触发 Session 回收

原始问题快照 `MCP-WORKER-02-cancel-during-send-drain`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并集成 b6f1a246，协调者真实入口与相邻回归通过。独立于 MCP-WORKER-01 的错误诊断问题。

协调者在复核相邻取消边界时提出待验证假设。修复者先在 b7ab009ba8b263169d74fadfa68d4ebafd1bb244 上使用真实 ExecutionSession.execute、当前 runtime 子进程与实际 IPC，先以健康调用建立 worker，然后只在父进程内存中阻塞 writer.drain()。代码先经过生产 writeMessage 写入，实际 runtime 已输出 sent:1，再取消工具 task；未修改生产代码后才取得以下事实。


来源 `cua_issues:historical/source-records/cua-dataset/MCP-WORKER-02-cancel-during-send-drain.md`。

[同月目录](INDEX.md)

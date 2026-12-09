---
topics: ["target-binding", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/e34-stale-modal-forensics.zh-CN.md"]
---

# D12-064 e34 原生模态拦截取证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮实际源码为 1212b336ab0539b01c88035ae4c2ed8fd2e7d032，签名驱动 SHA256 为 81a2989efb5ce4e0961b9131fa178e8eacc612b0162106de3a6509a1f9fd2af3。Shotcut 自有实例 PID 10437。下列 req 均来自 已封存原生日志，SHA256 4cc7b135ec614cf875770369c81335a1200eabe87803b1247f27ce8b4ed116dd。原始文件、虚拟机与项目源码均保持原样。 调度版本

e25，15:33:48.706–52.071 UTC，req495 · 对 Save Repaired XML 的 Save 派发 AXPress。req491 仍为正向模态，req498 只剩物理窗口行且 modal=null，req503 已不展示该窗口，却没有它的 endedWindows。

## 验证及边界

视觉目录对精确 WindowServer 生命周期做 releaseEndedScopes，仅有可靠结束证据时才退役；普通 AX 目录不向 reader 传入历史模态提示。视觉目录会传入提示，检查时若无当前行、明确关闭证据或适用的已失活 sheet 证明，报通用不完整原因。由此，同一个 app-change token 下普通树目录的成功与视觉目录的警告可以并存。 目录取样与保留 · 视觉目录警告

视觉坐标的 begin 在几何/事件准备之前走捕获绑定与新鲜输入边界。原生用 exact CG/进程存在性和 AX 身份、父成员关系重新判断提示，再扣除已证明无关的独立窗口。选中窗口路径起点就是 native 14，故 14 自己无法触发这条 subset 拒绝。此错误也区别于下一条“当前活跃模态的所有权不明”。 捕获输入绑定 · 输入边界 · 模态提示重验

原件涉及 发生了什么、可证明的模态范围、代码边界与最小取证。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/e34-stale-modal-forensics.zh-CN.md`。 内容摘要 `c72363c5df34de16`。

[同月目录](INDEX.md)

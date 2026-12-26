---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-end-to-end-breakdown.md"]
---

# 1029 节点真实鲜读：时间边界与剩余工程热点

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

2026-11-07。仅离线阅读已经完成的真实 MCP 测量、当前/B0 源码及录制数据剖析；未修改产品、启动驱动或操作桌面。B0 为 68b58dc。真实测量及逐次命令见 原生分解、原生完整数据，SDK 分段见 JSON。最终三版本对照 保留了 pre-details 历史样本：名称批次收益保持，额外展示图 GC 回收已由 92434/轮降至 12/轮；完整鲜读仍约 5.18 秒，RSS 未下降。锁屏期间候选不纳入对照。

五次 03-fresh-read 工具调用为 5059.96–5388.09 ms，中位 5284.60 ms。每次都是相同窗口范围、树观察，返回 306 字符的 unchanged diff，零图片，六个原生命令。1029 个原生节点采集完整；输出中的 partial 来自原有附属内容目录发现覆盖，并非此次节点树采集超时。这个事实不能用于删除该覆盖提示。

## 验证及边界

trace 汇总脚本 只读既有日志，分别保留 passed 的 candidate-unlocked/pre-details 与 candidate-final；锁屏 candidate-natural 明确排除。

离线剖析脚本 使用录制载荷与明确源码路径，不创建 Computer。

原件涉及 真实调用显示的瓶颈、录制载荷离线剖析、一次 GC 分阶段补充、可实行的纯工程后续项、对可达下限的修正、复现与局限。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-end-to-end-breakdown.md`。 内容摘要 `cb823eb9e1af2be4`。

[同月目录](INDEX.md)

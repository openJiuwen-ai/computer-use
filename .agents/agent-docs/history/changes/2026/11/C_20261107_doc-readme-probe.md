---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/README-probe.md"]
---

# Presentation 局部生命周期改动的离线对照

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。本记录只说明录制事实处理的证据，不代表真实 SDK 调用、原生采集或任务链验收。

所有非候选模块从 multi-window-popup-ga/computer-use@68b58dc 加载。候选仅覆盖 6c03/computer-use 的四个文件：

## 验证及边界

presentation_probe.py：隔离加载与测量脚本。

baseline.json、candidate.json、candidate-reverse.json、baseline-reverse.json：每轮墙钟／CPU、GC、峰值及实际模块清单。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/README-probe.md`。 内容摘要 `61b07ba11a3099e5`。

[同月目录](INDEX.md)

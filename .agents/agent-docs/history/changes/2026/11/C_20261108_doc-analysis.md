---
topics: ["input-routing", "window-observation", "performance"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-075/attempt-001/evidence/blender-live-write-cost/analysis.zh-CN.md"]
---

# D11-075 Blender 写入耗时与菜单定向点击

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

真实 DeepAgent 运行 20261108T120729Z-ec2c601e，SDK 6a3bebe9d6198983e616dbf42e24595c82065f36，签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516，Blender 5.0.0，Worker01 自有进程 PID 92875、主窗口 CG 7762、窗口帧 (0,30,1440,820)。执行达到时间预算后以 130 退出。本文只判定执行路径与可观测效果，整项任务的产物、作用域与清理单独判定。 模型日志 · 原生归档 · 阶段与动作提取

e3 首读树与图 · 2.779 s · 主窗 AX 只给出 9 个原生记录，已知 Window Sharing 附属窗给出 3 个；Blender 场景变化主要由截图呈现

原件涉及 写入延迟分布、View 菜单的定向与全局对照、下一次最小实测。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-075/attempt-001/evidence/blender-live-write-cost/analysis.zh-CN.md`。 内容摘要 `9285c6a97b15946b`。

[同月目录](INDEX.md)

---
topics: ["build-runtime", "architecture", "performance"]
sources: ["cua-docs:runtime-and-driver-latency-research-20261107.zh-CN.md"]
---

# 时延目标下的语言、SDK 与驱动架构研究

设计或调查。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。研究基线：multi-window-popup-ga/computer-use@68b58dc。

实施入口更新：工程时延优化总设计与分阶段文档。用户最新限定本轮只做工程效率优化，不改算法和实际系统后端执行路线；因此下文 SCStream 观察源、AX 策略、helper 生命周期及协议／进程重组等研究候选，不自动进入本轮实施。具体范围与采用门槛以新总设计为准。

## 机制与选择

全 SDK 改 Rust／C++ · 暂不立项；先用局部内核证明 CPU 收益，避免大范围功能回归

Swift 驱动改 Rust／C++ · 没有明确收益依据；原生系统调用时间不会自动缩短

## 验证及边界

编码实验脚本、结果及说明。

command 与 native 时间边界数据。

原件 `cua-docs:runtime-and-driver-latency-research-20261107.zh-CN.md`。 内容摘要 `b2cd4f5ce435dbac`。

[同月目录](INDEX.md)

---
topics: ["window-observation", "performance"]
sources: ["cua-docs:read-write-latency-analysis-and-plan-20261107.zh-CN.md"]
---

# SDK 读写调用耗时：实际证据、瓶颈与保行为优化方案

设计或调查。日期 2026-11-07 采用来源标明的日期。

有明确的优化空间，第一优先级是观察数据的处理成本。 当前慢点不仅在系统 API。腾讯会议 168 节点的一份录制观察，紧凑 JSON 约 2.62 MB；当前代码仍要经过协议验证、查询事实、不可变语义记录、展示事实、投影、编号、比较基线和交付等处理。离线 CPU 剖析确认了可观的转换、复制、序列化和垃圾回收成本。

不同写入的瓶颈不同。 最新真实验收中，打开时长菜单约 806 ms，其中原生 execute 约 65 ms；选择 10:00 约 1992 ms，其中 execute 约 1442 ms，包含三轮滚动准备。前者适合优先优化周边处理，后者不能靠缓存表单树解决全部耗时。

## 机制与选择

日期：2026-11-07。状态：分析与提案，尚未实施。

实施入口更新：工程时延优化总设计与六个阶段已统一后续任务和不劣化验收。本篇保留分析证据，旧阶段编号与候选范围不再作为实施顺序；算法、后端路线、现场义务和完成条件遵循新总设计。

## 验证及边界

以下源码路径均相对于本轮主要分析版本 multi-window-popup-ga/computer-use@68b58dc：

SDK 顶层计时 · computer_use_engine/interaction/controller.py：SessionController.run

原件 `cua-docs:read-write-latency-analysis-and-plan-20261107.zh-CN.md`。 内容摘要 `595b7b71c794d434`。

[同月目录](INDEX.md)

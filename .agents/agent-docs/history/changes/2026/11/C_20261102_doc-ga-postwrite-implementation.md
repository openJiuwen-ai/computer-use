---
topics: ["action-receipts", "window-observation"]
sources: ["cua-docs:ga-postwrite-implementation.zh-CN.md"]
---

# 写入回执与相关观察：阶段 1 实施记录

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

原 ControllerWritePipeline 只执行、发布回执并构造 status/detail。调用方需要额外发起 read 才能取得后续观察；若调用方在同一个脚本里手动写入再读取，读取失败又可能掩盖前面已经执行的事实。现有原生派发／去重／清理、写入 Gate、图像交付和固定 App 身份全部保留。

现在同一个父流程显式组合：执行原写入 → 发布原回执 → 对原观察范围做一次有界只读观察 → 构造公共结果。没有调用公开 API，没有从观察再进入写入，也没有用观察结果判断业务成功或决定重放。

## 机制与选择

日期：2026-11-02。源码起点 98bc48df9a41bff1083ca6099ef8e02f0493c393，本记录对应其后的未提交增量。并行的授权与 D29 改动由各自记录解释；本文不把阶段 1 的局部完成记为整个 SDK GA 完成。

## 验证及边界

本增量没有新增公共写入准入条件。写入自身失败的既有异常／清理行为不变；成功写入后的读取失败不进入 WriteFailureBoundary，不清除此前回执，也不触发 Gate 换路重试。

第一轮真实 SDK close 场景揭示了本增量中的一个错误假设：将“read 返回对象”直接记为 window_lifecycle=observed。原始失败证据保留在 close 结果。日志中后续目录请求 77 和 83 仍列出原根及一个成员，capture 80/86 均失败；独立 fixture 已记录 rootClosed=true，但 SDK 当时并没有确切销毁证据。因此修正为：没有请求内容时 unavailable＋组件错误，生命周期 unknown；只有明确身份失效才能 closed。没有添加业务等待或根据 fixture 的状态伪造 SDK 事实。

原件 `cua-docs:ga-postwrite-implementation.zh-CN.md`。 内容摘要 `ae3be0bd0b6dac79`。

[同月目录](INDEX.md)

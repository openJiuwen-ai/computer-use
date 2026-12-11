---
topics: ["verification"]
sources: ["cua-docs:geo-a11y-compress/target-preservation-repair-20261127.zh-CN.md"]
---

# 操作目标与状态保留修复验收

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

2026-11-27。工作树 codex/ax-rendering-pipeline，基础提交 a3f4eb8f。验证范围从已采集原始帧到模型收到的首次正文和增量，以及 macOS 集合选择的实际写入和读回。

## 机制与选择

Windows 同框父子。 旧的专用折叠恰好要求两个不同的 UIA 对象都支持 Invoke，随后删去父对象的展示入口。已移除这条例外，普通布局包装继续使用已有压缩规则。父子有相同边界和动作名时，模型仍可分别指定原对象。

## 验证及边界

Python 单元及回归 730 项通过，1 项 Windows GDI+ 专用测试在 macOS 跳过。Rust 262 项通过。Swift 9 项通过。

以修复后的读引擎重新播放 38 份真实应用历史窗口帧，检查其中 3,462 个从根可达且明确报告 AXPress、AXPick 或 AXShowMenu 的目标。绑定缺失 0、展示引用缺失 0、正文编号缺失 0。系统设置 GIMP 行及其开关的各自编号和能力也保留在单行差分中。

原件 `cua-docs:geo-a11y-compress/target-preservation-repair-20261127.zh-CN.md`。 内容摘要 `9996d3cadf10f2aa`。

[同月目录](INDEX.md)

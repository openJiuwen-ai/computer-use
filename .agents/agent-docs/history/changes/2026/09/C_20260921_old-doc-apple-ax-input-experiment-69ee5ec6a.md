---
topics: ["input-routing", "window-observation", "documentation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/apple-ax-input-experiment.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Apple AX 文档与 LibreOffice 实际输入对照

研发或验收记录。日期 2026-09-21 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-21。目的：确认“聚焦请求返回成功，但应用仍报告其他输入目标”时，怎样真正完成输入，而不是只验证 API 返回码。

## 机制与选择

这次区分出了两个问题：

窗口输入准备：后台设置主窗口或发送原生聚焦请求，未能保证 LibreOffice 的实际键盘响应链跟随目标。前台激活后，名称框输入可以正常完成。没有实测依据可以宣称 Apple 的公开 AX API 能强制任意应用完成纯后台输入。

## 验证及边界

所有实验文件在 .artifacts/apple-input-20260921/：

probe.swift：原生 AX 属性、通知和单字符诊断；只允许独立测试 PID 及测试文档。foreground-key.jsonl、background-other-window.jsonl、formula-key.jsonl、raise-focus-key.jsonl 分别记录原始事件和回读。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/apple-ax-input-experiment.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `cddaa19f30c41a59`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/apple-ax-input-experiment.zh-CN.md)

[同月目录](INDEX.md)

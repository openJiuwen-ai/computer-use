---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/libreoffice-open-diagnosis-20260922.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# LibreOffice「打开」操作失败复现与根因

研发或验收记录。日期 2026-09-22 采用来源标明的日期。

两种失败都已在独立 LibreOffice 实例中复现，但发生在不同层次：

剩余文档没有可读的主窗口或焦点窗口，点击 Open · SDK 在窗口准备阶段拒绝；同一状态下直接 AXPress 可以打开对话框 · 原生菜单动作被统一施加了键盘窗口就绪的前置条件

## 机制与选择

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-22。范围：ReAct 会话第三轮的第 4 步（点击菜单命令）和第 7 步（⌘O）。本文保留修复前的诊断事实；后续实现及复测见 工作窗口选择与原生动作验收。默认桌面模式没有改变。

## 验证及边界

全部诊断脚本、原生状态、SDK 日志和截图位于仓库的 .artifacts/lo-open-root-cause-20260922/（本地诊断产物，不作为发布文件）。其中 run.mjs 是本轮的一次性测试驱动；原生小脚本含本次独立进程的 PID，仅用于本次诊断，不是生产实现。

旧轨迹：tools/react_demo/runs/2026-09-22T07-31-55-090Z-DNcjtq/trace.jsonl，第三轮。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/libreoffice-open-diagnosis-20260922.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b77467817bdfdf9c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/libreoffice-open-diagnosis-20260922.zh-CN.md)

[同月目录](INDEX.md)

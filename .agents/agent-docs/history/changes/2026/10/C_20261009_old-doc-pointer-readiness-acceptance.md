---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/pointer-readiness-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 键盘焦点与鼠标目标就绪（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

## 机制与选择

跨应用验收中，Finder 的“前往文件夹”已成功替换路径，但对同一元素调用 pressKey("Return") 时，准备点击被拒绝：实际命中的是原前台窗口。没有发送 Return，模型只能重新观察后改用窗口按键。

这里有两个独立的系统状态，原实现没有完整处理：

## 验证及边界

DelayedPointerProbe 有三种不依赖业务应用的场景：

先成为键盘窗口，300 ms 后完成排序 · 准备点击命中原前台，未提交 · 原生 Raise 一次，Return 提交一次；内容不变

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/pointer-readiness-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `c7807e7497025977`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/pointer-readiness-acceptance.zh-CN.md)

[同月目录](INDEX.md)

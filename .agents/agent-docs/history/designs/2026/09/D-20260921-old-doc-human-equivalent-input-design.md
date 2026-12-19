---
topics: ["input-routing", "architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/human-equivalent-input-design.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 与人类操作路径一致的输入：根因与解决方案

设计或调查。日期 2026-09-21 采用来源标明的日期。

当前实现把应用提供的无障碍能力、后台定向事件和正常桌面输入结合在一条依赖链中。三者并不等价：

AX 对象是应用提供的语义接口，可能对应显示文本、代理对象或尚未建立的编辑器。

## 机制与选择

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

日期：2026-09-21。状态：诊断与设计，尚未实现或完成新一轮桌面验收。

## 验证及边界

直接 AX 写入及 Codex 对照报告。

本机 .artifacts/semantic-input-20260921/、.artifacts/codex-input-20260921/：此前真实调用及截图。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/human-equivalent-input-design.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `cdd375e54f11e6cc`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/human-equivalent-input-design.zh-CN.md)

[同月目录](INDEX.md)

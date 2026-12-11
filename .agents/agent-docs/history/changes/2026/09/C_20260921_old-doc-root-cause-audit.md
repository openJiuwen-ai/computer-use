---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/root-cause-audit.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 通用性与根因审计

研发或验收记录。日期 2026-09-21 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-21。审计当前优化分支、selected 任务轨迹、独立原生测试与后端源码。结论：多数修复作用于通用机制，但仍有应用特定的保护和未覆盖的能力，不能宣称“所有问题均已通用解决”。本轮继续修正了准备与派发之间的目标失效问题；stage14 已通过新增的原生桌面回归，真实任务复测继续进行。

## 验证及边界

已有 GUI 证据对应 stage11：输入27项、多窗口12项、系统文件面板、独立 GTK 和辅助窗口测试；selected1 的实际 GIMP 任务另有纯导出对照，selected2 的内容检查通过但读盘重开仍待完成。详细路径及限制见阶段验收。这些证据不能算作本轮新增行为已经通过。

本轮新增独立输入场景共7项：Element/App 输入首字符后换文档、聚焦期间换文档、聚焦期间复用控件身份、重新观察后的两项正常输入，以及鼠标移动事件引起控件换位时不发送按下/抬起。stage14 实机共 34 项输入检查通过，原有自动补全、选择、数值、容器检查保留。具体字段内容、未发送的剩余字符串、原生鼠标日志与结果截图一致；连续桌面采样也通过，证据 .artifacts/element-input-1789946544454/。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/root-cause-audit.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `2b45b0063afd9569`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/root-cause-audit.zh-CN.md)

[同月目录](INDEX.md)

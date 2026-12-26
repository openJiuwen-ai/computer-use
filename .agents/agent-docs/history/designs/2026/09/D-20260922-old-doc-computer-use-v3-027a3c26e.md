---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v3/computer-use-v3.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# Computer Use v3 设计方案

设计或调查。日期 2026-09-22 采用来源标明的日期。

模型应表达“在这个输入框输入”“点击这个按钮”“查看导出弹窗”，后端处理应用实例、进程、窗口、编辑器和事件路由。正确性同时包括：正常目标能执行；目标确实不明时不误操作；信息不完整时仍有可用的观察和操作路线。

v3 保留 Computer → App → Element 三个操作对象，作出以下决定：

## 机制与选择

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-22。状态：核心接口与 macOS 实现已完成；主要验收、已知限制与未验证范围见实现进度。Windows/Linux 仅有统一契约与映射方案，原生后端尚未实现；画中画按用户要求暂缓。 “v3”是这一版契约的名称，不修改当前 package.json 的版本。

## 验证及边界

这份设计本身只做文档、声明和示例检查，不运行真实桌面验收，也不恢复此前用户已暂缓的长时间实验。实现阶段按少量关键机制和完整操作链验收，不无限扩展边界场景。

shared 保留默认配置：后端不主动激活系统前台、不移动真实鼠标，不承诺应用自身不会打开窗口或请求前台。它也不是多用户桌面隔离。

原件 `cua-programmatic-toolkit:docs/archive/designs/v3/computer-use-v3.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `903272ab7bba11ef`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/designs/v3/computer-use-v3.zh-CN.md)

[同月目录](INDEX.md)

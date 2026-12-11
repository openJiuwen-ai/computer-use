---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/cua-mechanism-comparison-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# cua-driver 五项点击机制逐项对照与修复

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

CUA target focus record 是否优于现有后台准备 · 不接受首次鼠标的冷态 AppKit 窗口，两种准备后首击都只建立 key window，内容回调均为 0 · 未证明替换配方能修复；保留派发前的后台 click／drag 限制与已有获准前台准备

私有窗口位置字段应使用局部点还是屏幕点 · 固定项目事件构造，在两个 2× 显示器上，局部点命中原控件，屏幕点未命中 · 保留当前配方的窗口局部坐标，不照搬另一完整配方的字段值

## 机制与选择

2026-10-23。范围限于此前 cua-driver 调研中的五项差异：后台窗口准备、窗口位置字段、PID 投递通道、焦点／窗口变化观察，以及 AXPress 返回错误后的 toggle 局部效果确认。前台精确窗口 make-key 和普通 AXPress 文档上下文准备已有独立验收，本轮保留。

最终补测已完成：包含生产 mouseEntered 的 AppKit 两屏矩阵、Qt 6.12.0 对照、最终制品 toggle 正反例及 Finder 实际任务均符合预定判据。只确认一项需要行为修复的局部效果确认缺口；其他机制差异没有证明需要替换当前实现。原生场景的后台首击兼容性限制仍然保留。

## 验证及边界

已通过：最终固定源码独立 Swift 构建；NativeClickTests、NativePipelineContractTests、NativePointerTests；初次 8 项、当前工作树 9 项原生架构检查；40 项 Python click pipeline／native click contract 回归。原生回归覆盖稳定、未变、瞬时回退、radio 变为 off、失读、cannotComplete、取消及末次读回期间到期，且所有情况均只派发一次并禁止续投。末次期限检查变更后重跑点击回归及四个 toggle／Finder GUI 链，坐标与通道未变。

ax-call-boundary/ 还保存了最终 AXMessaging 的离线原生调用边界探针：仅在测试进程拦截两个 AX 函数，不转发任何真实 UI 动作。配置成功时 callback 与动作各一次且顺序正确；配置返回 failure／actionUnsupported／cannotComplete 时 callback 与动作均为零，原配置错误保持不变。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/cua-mechanism-comparison-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `6a194185b3db0408`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/control/cua-mechanism-comparison-20261023.zh-CN.md)

[同月目录](INDEX.md)

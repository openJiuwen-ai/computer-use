---
topics: ["action-receipts", "input-routing", "architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/click-dispatch-pipeline.zh-CN.md@505c4a16c319", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 跨平台点击派发 Pipeline 重设计

设计或调查。日期 2026-10-22 采用来源标明的日期。

三端调研分别见 macOS、Windows、Linux。CUA 参照固定提交 cd134c2431ee9c88118080b5a40a0b120eaaecd1；Codex 只有 macOS 26.1015.1001540 的新版静态逆向证据，不推断其 Windows／Linux 实现。设计调研阶段未新增实机验收；后续实施的实测单独记录在上述验收文档中。

本项目读取的是 HEAD e6a1dcec94ffd29222940621f0a7842d1d725e8a 后的未提交工作树。三端报告与本方案直接引用的源码交付时快照、逐文件 SHA-256 位于本机 .artifacts/click-pipeline-design-20261022/；这不是新的执行验收。已有腾讯会议同进程对照证明后台请求没有被校验挡住、事件已到进程监听点、用户置前台后入口可打开；尚未确定 Qt 内部拒绝事件的具体原因。

## 机制与选择

object_action · 对保留的原对象执行一个已选语义动作 · AX、UIA、AT-SPI Action

surface_pointer · 原生机制将鼠标事件定向到确切窗口／表面 · macOS 窗口定向事件；其他平台未实现的机制不得假报可用

## 验证及边界

A：事实与合同 · 点击候选、准备影响、传输证据、继续约束及 fixtures · 公共和三端 codec 一致；覆盖新/旧 SDK × 新/旧驱动、v1 显式启用及不支持版本；未知/部分/清理失败无法获得 replay 许可

B：结构迁移 · 三端所选候选内部的 Pipeline/Pass、唯一 ledger · 保留既有原生调用顺序、等待、通道和副作用；架构检查通过

原件 `cua-programmatic-toolkit:docs/proposals/v6/click-dispatch-pipeline.zh-CN.md@505c4a16c319`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `434bea675696faf3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/proposals/v6/click-dispatch-pipeline.zh-CN.md)

[同月目录](INDEX.md)

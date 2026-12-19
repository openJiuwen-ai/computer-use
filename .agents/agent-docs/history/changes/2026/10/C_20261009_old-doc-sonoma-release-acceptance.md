---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/sonoma-release-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# [macOS] macOS 14／Swift 6.0 发布验收

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

本轮使用独立 macOS 14.8.3（23J220）Apple Silicon 虚拟机、Swift 6.0.2（Xcode 16.1）及 Node.js 22.18.0。代码基线为 eb44993 的纯 Git 归档，加本文记录的兼容性修改；没有混入工作区其他未提交改动。旧系统的实际构建暴露了此前仅用新编译器指定 macOS 14 目标无法发现的问题。

## 机制与选择

Package.swift 声明 Swift 6.0 和 macOS 14，但原生构建在真实 Swift 6.0.2 失败：

ObservationRetry 与 ForegroundAssist 在 MainActor 上执行，却没有给其异步回调声明相同隔离。旧编译器将回调视作跨执行器调用，非 Sendable 的观察结果无法跨界。显式声明回调为 @MainActor，与实际 UI 执行约定一致。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/sonoma-release-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `0775c486cdaa719d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/sonoma-release-acceptance.zh-CN.md)

[同月目录](INDEX.md)

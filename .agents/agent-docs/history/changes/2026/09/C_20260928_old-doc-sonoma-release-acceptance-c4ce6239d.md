---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/sonoma-release-acceptance.zh-CN.md", "document-revision:bb51c9521851a82d2749d2501a4992443c73ce0d"]
---

# [macOS] macOS 14／Swift 6.0 发布验收

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

本轮使用独立 macOS 14.8.3（23J220）Apple Silicon 虚拟机、Swift 6.0.2（Xcode 16.1）及 Node.js 22.18.0。代码基线为 eb44993 的纯 Git 归档，加本文记录的兼容性修改；没有混入工作区其他未提交改动。旧系统的实际构建暴露了此前仅用新编译器指定 macOS 14 目标无法发现的问题。

虚拟机来自 CirrusLabs Sonoma Xcode 镜像，固定 digest sha256:f181b76eede9acd7a6db76438a4cf73e76550c3f9e8104aed16347122e132184，由独立 Tart 环境启动。镜像默认关闭 SIP 并带 CI 权限；本轮先进入 Recovery 执行 csrutil enable，正常重启确认 SIP 开启，再对用户及系统运行标准 tccutil reset All。没有修改 TCC 数据库。

## 机制与选择

Package.swift 声明 Swift 6.0 和 macOS 14，但原生构建在真实 Swift 6.0.2 失败：

ObservationRetry 与 ForegroundAssist 在 MainActor 上执行，却没有给其异步回调声明相同隔离。旧编译器将回调视作跨执行器调用，非 Sendable 的观察结果无法跨界。显式声明回调为 @MainActor，与实际 UI 执行约定一致。

原件 `cua-programmatic-toolkit:docs/sonoma-release-acceptance.zh-CN.md`。 版本 `bb51c9521851a82d2749d2501a4992443c73ce0d`。 内容摘要 `412065c213647092`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bb51c9521851a82d2749d2501a4992443c73ce0d/docs/sonoma-release-acceptance.zh-CN.md)

[同月目录](INDEX.md)

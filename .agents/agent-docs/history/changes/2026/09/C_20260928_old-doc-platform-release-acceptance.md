---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/platform-release-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 发布环境兼容性验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

同一干净候选另对 17 个核心应用各读取两次全量观察，共 34 次成功，均有窗口截图；中位耗时 498 ms，最大 1,818 ms。427 个桌面样本完整覆盖，最大间隔 105 ms；严格 shared、前台辅助关闭，未观察到前台、鼠标、修饰键或剪贴板计数变化。这是观察冒烟回归，不计为新增业务任务，也不将两次读取当成两个应用。

所有后端 Swift 源码分别以 arm64-apple-macosx14.0 和 x86_64-apple-macosx14.0 做 Swift 6 类型／系统 API 可用性检查，均通过；预览程序 ARM64 macOS 14 检查也通过。当前驱动 Mach-O 的最低系统版本为 14.0。这些结果只验证编译目标，不代表在 macOS 14 或 Intel 硬件上实际执行通过。Xcode／Command Line Tools 本身的宿主要求仍需单独满足。

## 验证及边界

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-28。本轮以 22c8473 干净归档验证 README 的最低 Node.js 要求，并完成独立虚拟机的首次授权、整机重启与真实任务。它补充跨应用验收，不以编译通过替代真实系统运行。

原件涉及 Node.js 22.18、最低运行时的真实 Agent 任务、macOS 目标与启动提示、隔离环境准备、首次授权与整机重启。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/platform-release-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `fb2369afb54a2a1f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/platform-release-acceptance.zh-CN.md)

[同月目录](INDEX.md)

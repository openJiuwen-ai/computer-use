---
topics: ["build-runtime"]
sources: ["cua-docs:macos-local-driver-build.zh-CN.md"]
---

# [macOS] macOS 本地开发驱动构建

研发或验收记录。日期 2026-11-25 采用来源标明的日期。

在 ax-rendering-pipeline 工作树中，从已获辅助功能和屏幕录制权限的终端或 Codex 启动 Agent。SDK 默认将本工作树的 Swift 裸驱动作为子进程启动，已有的 Jiuwen CUA.app 不影响驱动选择。

首次准备环境或修改 Swift 驱动后，在同一工作树运行 uv run --no-sync computer-use-build 生成裸驱动。要检查权限，在平时启动 Agent 的同一宿主运行 uv run --no-sync computer-use-permissions。输出中的 executable 应指向 os_adapter/macos/.build/release/computer-use-driver。

原件 `cua-docs:macos-local-driver-build.zh-CN.md`。 内容摘要 `86b52896c1981a92`。

[同月目录](INDEX.md)

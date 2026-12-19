---
topics: ["preview", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/application-preview-20261008.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 应用共享画中画验收（2026-10-08）

研发或验收记录。日期 2026-10-08 采用来源文件或批次日期。

画中画现在只包含目标应用名和实时共享画面。后端使用 ScreenCaptureKit 的 display + includingApplications 过滤器，由系统纳入新窗口与关联的文件对话框，保留位置和遮挡关系。无障碍树不参与预览取景；预览帧不进入模型观察、输入坐标映射或动作回执。过滤方式参考 Apple 的 ScreenCaptureKit content filter 与 WWDC22 应用／子窗口共享说明。

npm run test:application-preview：通过。用两个一次性 AppKit 应用，生产后端 → SDK → MCP 通知 → 本机原生小窗；测试保持屏幕唤醒，结束后清理测试进程。最终记录：report.json。

原件涉及 修正与回归。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/application-preview-20261008.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `72ea0c927c6c255a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-10/agent/application-preview-20261008.zh-CN.md)

[同月目录](INDEX.md)

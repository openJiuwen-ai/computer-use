---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/desktop-motion-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 动态桌面仍可观察，输入依据单独校验

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

最终候选的 Mail 任务遇到置顶窗口遮挡。后端按真实鼠标落点拒绝点击，随后模型调用 computer.read() 试图确认完整桌面；两次读取因采集期间窗口列表变化而失败，截图也被丢弃。这把“图像是否可用于理解界面”和“能否据此安全派发输入”混为一个条件，削弱了视觉诊断能力。

置顶遮挡本身不是坐标校验错误。本轮原生 WindowServer 记录显示目标文档在普通层，而 Codex/ChatGPT 窗口在较高层，覆盖目标落点。修复没有忽略覆盖窗口、隐藏用户窗口或将鼠标事件发给错误应用。

## 验证及边界

使用普通 AppKit 窗口持续移动，不依赖 Mail、Codex 或任何业务应用。在独立 macOS 26.5.2／Apple Silicon、SIP 开启的虚拟机中，经公开 SDK 执行：

旧实现稳定复现 desktop windows moved or changed during capture，拿不到 PNG。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/desktop-motion-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b39f9134c1bf7a72`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/desktop-motion-acceptance.zh-CN.md)

[同月目录](INDEX.md)

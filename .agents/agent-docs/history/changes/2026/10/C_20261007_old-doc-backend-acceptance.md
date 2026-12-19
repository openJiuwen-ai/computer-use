---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/status/windows-backend-acceptance.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Windows] Windows 后端实施与验收

研发或验收记录。日期 2026-10-07 采用来源标明的日期。

> 当前入口（2026-10-14）：Windows 协议 5 与 Python 本机 Agent 已有实机验证，见v5 最新账本和Windows 部署指南。本页是旧版历史记录，下文“协议 3”“尚无本系统验证”均对应各自记录日期。

> 2026-10-12 目录清理：旧 TypeScript／Node 源码及下列 npm 命令已删除；本页保持历史证据，当前 Python 构建与测试见开发指南。

## 验证及边界

WindowsProbe包含目标输入框、无关输入框、独立见证窗口、提交按钮、原生滚动区域和模态对话框。断言读取应用自己记录的 TextChanged、提交值、MouseDown/MouseUp、滚动位置和前台窗口；不是仅检查 API 不报错。

严格 shared · 标准 Edit 后台替换中文/emoji，应用收到编辑事件；原生按钮提交真实内容；按原选区插入；无关字段不变；未授权的前台键盘在派发前拒绝

原件 `cua-programmatic-toolkit:docs/status/windows-backend-acceptance.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `685e05a935ea1959`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/status/windows-backend-acceptance.zh-CN.md)

[同月目录](INDEX.md)

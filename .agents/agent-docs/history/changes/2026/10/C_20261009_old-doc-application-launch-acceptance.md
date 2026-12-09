---
topics: ["foreground", "build-runtime"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/application-launch-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 应用启动时自行激活的恢复

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

第二套 macOS 环境的普通输入夹具暴露了一个请求边界问题：第一次 App.read() 启动测试应用时，应用自行进入前台；之后的输入虽然逐次恢复，却恢复到已经改变的前台。整个任务结束时没有回到启动前的应用。

## 机制与选择

NSWorkspace.OpenConfiguration.activates = false 表示请求后台启动，不能阻止应用在自己的启动回调中再次请求激活。之前仅输入请求使用 ForegroundAssist 恢复范围，可能启动应用的 readApp 没有进入这个范围。

现在 readApp 沿用同一个恢复流程，只在本次请求确实启动了已确认的目标时提供恢复目标。shared 且主机授权前台辅助时，可恢复启动前的应用；普通观察不会请求前台，exclusive 保持既有行为。结果写在观察备注，不把读取伪装成输入回执。已有的身份、前台归属和恢复条件保持不变，不按软件名分支，也不把未知的新应用当成可抢回的前台。

## 验证及边界

普通 AppKit 夹具在启动后延迟请求激活，记录系统实际返回值和当时前台 PID。旧干净版本在本机与虚拟机均复现前台遗留；未实际激活的试验保留，不能作为正例。

修复版本在 macOS 26.6.1 本机与 26.5.2 虚拟机均确认应用实际激活、读取正确窗口、返回恢复说明、第二次读取不重新启动。前台、鼠标、修饰键和剪贴板计数首尾一致；分别 54／33 次桌面采样，最大间隔 59／116 ms。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/application-launch-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `cae2337c347d6bde`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/application-launch-acceptance.zh-CN.md)

[同月目录](INDEX.md)

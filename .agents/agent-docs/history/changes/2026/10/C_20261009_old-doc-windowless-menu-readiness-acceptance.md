---
topics: ["target-binding", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/windowless-menu-readiness-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 无窗口菜单的接收者准备（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

Terminal 的“新建窗口”在派发之后自行取得前台，发生在请求原有的恢复期限之外。此次在 macOS 26.5.2 虚拟机用 4196628 干净归档重现：点击于 17:09:03.346 UTC 返回，采样于 17:09:03.534 首次发现 Terminal 在前台；之后直到 17:09:06.349 都没有读取界面。桌面采样和调用时间均在虚拟机内记录，因此可排除跨机器时钟差，以及“后续读取才触发激活”的解释。

## 机制与选择

现有后端对文档菜单先准备实际接收窗口，即使 AX 的 main/focused 状态已经匹配，也不把缓存状态当作响应链就绪证明。但无窗口应用直接采用“原生命令已声明、可以寻址”作为可执行依据，仅在菜单 disabled 时才准备前台。可寻址且 enabled 不等于回调所需的应用状态已经准备好。 两种菜单范围用了不一致的前置条件。

现在复用已有 prepareWindowlessApplication：宿主允许前台辅助时，在执行原生命令前准备应用级接收者。前后均确认仍是原进程、空窗口目录及无窗口接收范围；准备时出现文档／弹窗便停止旧命令，要求重新观察。空接收范围没有变化时保留精确原生菜单对象，同名兄弟不会被重新按标题选择；原对象／路径变更仍由既有校验拒绝。

## 验证及边界

扩展普通 AppKit WindowlessMenuProbe，菜单报告 enabled；回调记录自身是否 active。测试模式下，若 inactive 执行，则安排 1.6 秒后的原生激活。这个可控时序用于复现请求结束后取得前台的机制，并不声称 Terminal 内部也使用同样的定时器。

旧后端：命令回调恰好 1 次，但 callbackActive=false，延迟之后前台遗留在夹具，验收失败。89 次采样完整覆盖，最大间隔 59 ms。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/windowless-menu-readiness-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b3a78602adaaf029`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/windowless-menu-readiness-acceptance.zh-CN.md)

[同月目录](INDEX.md)

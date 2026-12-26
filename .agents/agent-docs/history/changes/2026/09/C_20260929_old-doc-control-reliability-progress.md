---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/control-reliability-progress.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 控制可靠性实施进度

研发或验收记录。日期 2026-09-29 采用来源标明的日期。

日期：2026-09-29。对应实施计划。总体状态：四个 MVP 的实现及计划内分层验收已完成。原生编辑和受控中断清理有重复验收；剩余键盘竞态与不支持的后台路线继续开放，见本文支持边界。

MVP 1：原生替换、效果与后续输入分离 · 已实现；普通替换、首回调失焦、双窗口、显式提交、格式化各 20 次；原生 ReAct 及 Mail 主题通过 · 不把全部控件改为 AXValue

## 机制与选择

原来的 defer 确实调用了 mouse-up，但取消跳过了正常路径已有的 30 ms 投递收尾，Driver.shutdown 等待操作返回后立即退出。CGEvent 的投递是异步的：诊断中系统事件监听已经看到了释放，应用却没有收到它、原生 cell.trackMouse 没有结束。只取消而不退出时正常，SIGTERM 快速退出在对照构建连续 5 次失败；仅改变 CGEvent 的事件源没有改善。让退出保留同样的投递收尾，SIGTERM／EOF 对照即通过。

## 验证及边界

新增或改善的原生编辑链合计 280 次重复通过；CONTROL-001 的 100 次焦点扰动包含在内。CONTROL-002 另有 100 次实际中断，固定种子和每次原生回调均保留。

原始 ForegroundAssistProbe 的完整回归通过：.artifacts/foreground-assist-1790652402140/。现在 xy 在失焦前整段进入原框，后续未观察的 App 文字仍被拒绝；取消测试改用原生搜索框的实际键盘路线，57 个字符后停止，所有已发按键配对释放、其他框不变。跨调用临时输入框、同应用窗口切换、模态开关及小数指针恢复均通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/control-reliability-progress.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `ffd263046b244b71`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/control-reliability-progress.zh-CN.md)

[同月目录](INDEX.md)

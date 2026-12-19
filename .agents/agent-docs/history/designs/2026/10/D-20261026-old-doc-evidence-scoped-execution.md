---
topics: ["target-binding"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/evidence-scoped-execution.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# 按证据范围执行：窗口生命周期与当前接收者

设计或调查。日期 2026-10-26 采用Git 提交日期。

本轮是行为修复，保持公开 Computer → App / Window → Element API、协议 5 和单一执行主干。目标是让目录缺口及无关子树不再阻断本来可执行的操作，同时保留目标身份、范围、模式、最终接收者与防重放边界。源码、离线机制和实机证据分别验收，不将 provider 夹具当成桌面成功。

旧 adopt() 用一次目录覆盖成员；子窗口在 partial 目录中缺失即被视为失效。refresh() 又在原生发现之前要求旧成员仍在，造成相同 Window 无法自行恢复。

## 验证及边界

必须成对覆盖：partial 漏项后旧 Window/Element 自行恢复与真实关闭/替换拒绝；未知成员不派发与恢复后单次派发；宽树/无关失败不影响已确认焦点与跨容器/跨窗口焦点拒绝；附带 focus 失败不退休 scope 与原 scope 失效继续传播；发现后焦点变化停止派发与可能已派发不重放。

tests/sdk/desktop/evidence_boundary_acceptance.py 使用独立 AppKit fixture：320 个静态节点、多个输入容器和独立窗口、真实 owned child 生命周期。输入与提交后的控件值和计数由 fixture 独立记录，目录缺失仅通过一次真实目录响应的窄故障注入模拟；原生窗口保持存在。保存截图、命令、源码/模块/驱动指纹、桌面采样和测试进程清理结果。该测试不代替 Windows/Linux 桌面验收，也不把模拟目录遗漏写成原生目录真实发生了超时。

原件 `cua-programmatic-toolkit:docs/proposals/v6/evidence-scoped-execution.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `d3c147a23540dd70`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/proposals/v6/evidence-scoped-execution.zh-CN.md)

[同月目录](INDEX.md)

---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/codex-click-dispatch-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# Codex Computer Use 点击派发路线：新版制品复核

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

当前坐标入口在 0x10007fd50 调用目标解析 0x10070ef38，在 0x1000808ec 尾跳 sendClick（0x1007059fc）。已检查的主线没有把坐标命中自动替换为 AXPress；控制器还存在特殊元素处理，未宣称所有分支已经穷尽。

MouseEventTarget 提供目标 PID、windowID、窗口 bounds 和坐标翻转标记。sendClick 在 0x100706040 取 windowID、0x100706044 取 bounds，并在 0x100706070 调用事件构造器 0x10075ed40。目标并非由当前前台应用隐式决定。

## 验证及边界

日期：2026-10-22。范围：本机已安装的 macOS Codex Computer Use 原生组件；不修改产品代码，不启动或附加被分析服务。本轮是静态逆向，不声称观察到了某次真实点击命中的分支。

后续腾讯会议单次坐标点击调查关联了实际请求、历史窗口数据及原生日志 PC，并补充合成焦点成功后使用原 flags 的分支；额外准备点击、最终 Command 位和前台恢复仍不能由该次日志确认。实际调用对照以该报告的证据分级为准。

原件涉及 1. 制品与方法、2. 元素点击：先考虑语义动作，再考虑可点击位置、3. 坐标点击：明确目标，再构造窗口定向鼠标事件、4. 最终投递：当前版本重新确认 post-to-PID 软链接、5. 后台准备：应用内部状态与真实系统前台分开、6. 仍需保留的未知。

原件 `cua-programmatic-toolkit:docs/research/control/codex-click-dispatch-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `acca0c370265cd63`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/codex-click-dispatch-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
